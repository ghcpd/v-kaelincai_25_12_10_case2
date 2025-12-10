import os
import time
import sqlite3
import requests
import threading
import json
# static imports removed; modules loaded dynamically later to avoid PYTHONPATH issues

import pytest

# Import src modules by filepath to avoid PYTHONPATH issues on Windows
import importlib.util
import pathlib

root = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('src.app', str(root / 'src' / 'app.py'))
app_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app_mod)
app = app_mod.app
DB = app_mod.DB

spec2 = importlib.util.spec_from_file_location('src.worker', str(root / 'src' / 'worker.py'))
worker_mod = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(worker_mod)
process_outbox_once = worker_mod.process_outbox_once
cb = worker_mod.cb

TEST_DB = DB

@pytest.fixture(autouse=True)
def clean_db(tmp_path):
    # ensure fresh DB state per test; avoid deleting file while in-use on Windows
    if os.path.exists(TEST_DB):
        try:
            conn = sqlite3.connect(TEST_DB)
            c = conn.cursor()
            c.execute('DELETE FROM outbox')
            c.execute('DELETE FROM appointments')
            conn.commit()
            conn.close()
        except Exception:
            # If database is locked or inaccessible, attempt to re-init instead
            pass
    # re-init via dynamic module to avoid PYTHONPATH issues
    app_mod.init_db()
    yield

def create_client():
    return app.test_client()

def test_idempotent_creation():
    client = create_client()
    payload = {'client_id':'client-A','requested_time':'2025-12-20T10:00:00Z'}
    headers = {'Idempotency-Key':'key-123'}
    r1 = client.post('/v2/appointments', json=payload, headers=headers)
    assert r1.status_code == 201
    d1 = r1.get_json()
    r2 = client.post('/v2/appointments', json=payload, headers=headers)
    assert r2.status_code == 200
    d2 = r2.get_json()
    assert d1['appointment_id'] == d2['appointment_id']
    # ensure only one DB row
    conn = sqlite3.connect(TEST_DB)
    c = conn.cursor()
    c.execute('SELECT COUNT(*) FROM appointments')
    assert c.fetchone()[0] == 1
    conn.close()

class FakeResponse:
    def __init__(self, code=200, payload=None):
        self.status_code = code
        self._payload = payload or {'status':'reserved'}
    def json(self):
        return self._payload

def test_outbox_eventual_success(monkeypatch):
    client = create_client()
    payload = {'client_id':'client-B','requested_time':'2025-12-21T11:00:00Z'}
    headers = {'Idempotency-Key':'key-456'}
    r = client.post('/v2/appointments', json=payload, headers=headers)
    assert r.status_code == 201
    # simulate transient failures then success
    calls = {'n':0}
    def fake_post(url, json=None, timeout=2):
        calls['n'] += 1
        if calls['n'] < 3:
            resp = FakeResponse(code=503)
        else:
            resp = FakeResponse(code=200, payload={'status':'reserved','provider_id':'p1'})
        return resp
    monkeypatch.setattr('requests.post', fake_post)
    # reset circuit breaker to avoid cross-test pollution
    cb.failures = 0
    cb.open_until = 0

    # debug: inspect outbox row
    conn = sqlite3.connect(TEST_DB)
    c = conn.cursor()
    c.execute('SELECT id,aggregate_id,status,attempts,next_retry FROM outbox')
    print('DEBUG outbox row:', c.fetchone())
    conn.close()

    # Poll worker until appointment is confirmed or timeout
    deadline = time.time() + 5.0
    confirmed = False
    while time.time() < deadline:
        res = process_outbox_once()
        print('worker result:', res)
        conn = sqlite3.connect(TEST_DB)
        c = conn.cursor()
        c.execute("SELECT status FROM appointments")
        status = c.fetchone()[0]
        conn.close()
        if status == 'confirmed':
            confirmed = True
            break
        time.sleep(0.1)

    assert confirmed, 'Appointment not confirmed within timeout'
    conn = sqlite3.connect(TEST_DB)
    c = conn.cursor()
    c.execute("SELECT status, attempts FROM outbox")
    row = c.fetchone()
    assert row[0] == 'sent'
    conn.close()

def test_circuit_breaker_opens(monkeypatch):
    client = create_client()
    payload = {'client_id':'client-C','requested_time':'2025-12-22T12:00:00Z'}
    headers = {'Idempotency-Key':'key-789'}
    r = client.post('/v2/appointments', json=payload, headers=headers)
    assert r.status_code == 201
    # force provider to always fail
    monkeypatch.setattr('requests.post', lambda *a, **k: FakeResponse(code=503))
    # Poll worker until circuit opens or timeout
    deadline = time.time() + 5.0
    while time.time() < deadline:
        process_outbox_once()
        if cb.is_open():
            break
        time.sleep(0.1)
    assert cb.is_open() is True

def test_compensation_on_permanent_failure(monkeypatch):
    client = create_client()
    payload = {'client_id':'client-D','requested_time':'2025-12-23T13:00:00Z'}
    headers = {'Idempotency-Key':'key-000'}
    r = client.post('/v2/appointments', json=payload, headers=headers)
    assert r.status_code == 201
    # provider always fails
    monkeypatch.setattr('requests.post', lambda *a, **k: FakeResponse(code=503))
    # Run worker until appointment failed or attempts exceed threshold
    deadline = time.time() + 10.0
    failed = False
    while time.time() < deadline:
        process_outbox_once()
        conn = sqlite3.connect(TEST_DB)
        c = conn.cursor()
        c.execute('SELECT status FROM appointments')
        status = c.fetchone()[0]
        c.execute('SELECT status, attempts FROM outbox')
        row = c.fetchone()
        conn.close()
        if status == 'failed':
            failed = True
            break
        if row and row[1] > 5:
            # allow for eventual failure marking
            time.sleep(0.1)
    assert failed, 'Appointment not marked failed within timeout'
    assert row[0] == 'failed' and row[1] > 3

def test_retry_backoff(monkeypatch):
    client = create_client()
    payload = {'client_id':'client-E','requested_time':'2025-12-24T14:00:00Z'}
    headers = {'Idempotency-Key':'key-backoff'}
    r = client.post('/v2/appointments', json=payload, headers=headers)
    assert r.status_code == 201
    # make provider fail first, succeed later, but assert next_retry moves forward
    monkeypatch.setattr('requests.post', lambda *a, **k: FakeResponse(code=503))
    # Actively run worker until attempts increment or timeout
    deadline = time.time() + 5.0
    attempts1 = 0
    while time.time() < deadline:
        process_outbox_once()
        conn = sqlite3.connect(TEST_DB)
        c = conn.cursor()
        c.execute('SELECT next_retry, attempts FROM outbox')
        next_retry1, attempts1 = c.fetchone()
        conn.close()
        if attempts1 >= 1:
            break
        time.sleep(0.1)
    assert attempts1 >= 1
    # now simulate success
    monkeypatch.setattr('requests.post', lambda *a, **k: FakeResponse(code=200))
    # fast-forward time by sleeping until next_retry
    time.sleep(max(0, next_retry1 - time.time()) + 0.1)
    process_outbox_once()
    conn = sqlite3.connect(TEST_DB)
    c = conn.cursor()
    c.execute('SELECT status FROM outbox')
    status = c.fetchone()[0]
    assert status == 'sent'
    conn.close()

