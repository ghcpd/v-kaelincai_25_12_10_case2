import pytest
from fastapi.testclient import TestClient
import sys, os

# ensure tests can import the local src/ package
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.service import app
from src.store import store
from src.models import AppointmentState
from mocks import calendar

client = TestClient(app)


def reset_state():
    # re-init store and mock behavior between tests
    store.appointments.clear()
    store.idempotency_map.clear()
    store.outbox.clear()
    calendar.set_behavior("success")


def test_healthy_path():
    reset_state()
    calendar.set_behavior("success")
    payload = {"organizer": "alice@example.com", "start_iso": "2025-01-01T09:00:00Z", "end_iso": "2025-01-01T10:00:00Z", "title": "Dental check"}

    resp = client.post("/appointments", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["state"] == AppointmentState.SCHEDULED
    # outbox delivered
    assert any(v["status"] == "delivered" for v in store.outbox.values())


def test_idempotency_key_prevents_duplicate():
    reset_state()
    calendar.set_behavior("success")
    payload = {"organizer": "bob@example.com", "start_iso": "2025-01-02T09:00:00Z", "end_iso": "2025-01-02T09:30:00Z", "title": "1:1 sync", "idempotency_key": "abc-123"}

    r1 = client.post("/appointments", json=payload)
    r2 = client.post("/appointments", json=payload)

    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json()["appointment_id"] == r2.json()["appointment_id"]
    # single outbox entry created
    assert len(store.outbox) == 1


def test_retry_and_backoff_then_success():
    reset_state()
    calendar.set_behavior("transient_fail_then_success")
    payload = {"organizer": "carol@example.com", "start_iso": "2025-01-03T10:00:00Z", "end_iso": "2025-01-03T10:45:00Z", "title": "Team retro"}

    resp = client.post("/appointments", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    # should be scheduled after retrying
    assert data["state"] == AppointmentState.SCHEDULED
    # ensure the mock saw at least 2 attempts
    assert calendar._transient_attempts["count"] >= 3


def test_timeout_propagation_marks_failed():
    reset_state()
    calendar.set_behavior("timeout")
    payload = {"organizer": "dan@example.com", "start_iso": "2025-01-04T08:00:00Z", "end_iso": "2025-01-04T08:30:00Z", "title": "Flight call"}

    resp = client.post("/appointments", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    # with timeout we eventually expect FAILED state
    assert data["state"] == AppointmentState.FAILED
    assert any(v["status"] == "failed" for v in store.outbox.values())


def test_permanent_failure_triggers_compensation():
    reset_state()
    calendar.set_behavior("permanent_fail")
    payload = {"organizer": "eve@example.com", "start_iso": "2025-01-05T12:00:00Z", "end_iso": "2025-01-05T12:30:00Z", "title": "Legal"}

    resp = client.post("/appointments", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["state"] == AppointmentState.FAILED
    # Outbox should be marked failed
    assert any(v["status"] == "failed" for v in store.outbox.values())
