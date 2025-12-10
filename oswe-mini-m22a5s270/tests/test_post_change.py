import os
import sys
import pytest
from fastapi.testclient import TestClient
# Ensure this repo's src package is imported before any other 'src' on sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import importlib.util
from types import ModuleType

# Create a synthetic 'src' package to host local modules and avoid clashes
import types
src_pkg = types.ModuleType("src")
sys.modules["src"] = src_pkg

# Load models into src.models
spec_models = importlib.util.spec_from_file_location("src.models", os.path.join(ROOT, "src", "models.py"))
models = importlib.util.module_from_spec(spec_models)
spec_models.loader.exec_module(models)
sys.modules["src.models"] = models
setattr(src_pkg, "models", models)

# Load utils into src.utils
spec_utils = importlib.util.spec_from_file_location("src.utils", os.path.join(ROOT, "src", "utils.py"))
utils = importlib.util.module_from_spec(spec_utils)
spec_utils.loader.exec_module(utils)
sys.modules["src.utils"] = utils
setattr(src_pkg, "utils", utils)

# Load service into src.service
spec_service = importlib.util.spec_from_file_location("src.service", os.path.join(ROOT, "src", "service.py"))
service = importlib.util.module_from_spec(spec_service)
spec_service.loader.exec_module(service)
sys.modules["src.service"] = service
setattr(src_pkg, "service", service)

client = TestClient(service.app)


def test_deterministic_output_repeated_calls():
    payload = {"tags": ["python", "fastapi", "testing"]}
    responses = [client.post("/aggregate-tags/v2", json=payload) for _ in range(5)]
    assert all(r.status_code == 200 for r in responses)
    csvs = [r.json()["tags_csv"] for r in responses]
    assert all(c == csvs[0] for c in csvs)


def test_idempotency_key_returns_same_response():
    payload = {"tags": ["a", "b", "c"]}
    key = "idem-key-123"
    r1 = client.post("/aggregate-tags/v2", json=payload, headers={"X-Idempotency-Key": key})
    r2 = client.post("/aggregate-tags/v2", json={"tags": ["x", "y"]}, headers={"X-Idempotency-Key": key})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json() == r2.json()


def test_outbox_flush_retries_and_delivers(monkeypatch):
    # Arrange: create an event by calling aggregate
    payload = {"tags": ["alpha", "beta"]}
    resp = client.post("/aggregate-tags/v2", json=payload)
    assert resp.status_code == 200
    event_id = resp.json()["request_id"]

    # Make a deliver function that fails twice then succeeds
    state = {"calls": 0}

    def flaky_deliver(ev):
        state["calls"] += 1
        if state["calls"] <= 2:
            raise RuntimeError("temporary failure")
        return True

    service._deliver_fn = flaky_deliver

    # Act
    flush = client.get("/outbox/flush")

    # Assert: delivered includes event_id
    data = flush.json()
    assert event_id in data["delivered"]
    assert data["failed"] == []

    # Cleanup
    service._deliver_fn = None


def test_outbox_flush_marks_failed_after_retries(monkeypatch):
    # Arrange: create an event
    payload = {"tags": ["one", "two"]}
    resp = client.post("/aggregate-tags/v2", json=payload)
    assert resp.status_code == 200
    event_id = resp.json()["request_id"]

    # Deliver function that always fails
    def fail_deliver(ev):
        raise RuntimeError("permanent failure")

    service._deliver_fn = fail_deliver

    # Act
    flush = client.get("/outbox/flush")
    data = flush.json()

    # Assert: event in failed
    assert event_id in data["failed"]
    assert data["delivered"] == []

    # Cleanup
    service._deliver_fn = None


def test_outbox_flush_empty_queue():
    # Ensure no events pending
    # Drain any remaining events
    client.get("/outbox/flush")
    resp = client.get("/outbox/flush")
    assert resp.status_code == 200
    assert resp.json()["delivered"] == []
    assert resp.json()["failed"] == []
