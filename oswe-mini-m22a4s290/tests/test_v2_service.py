import sys
import os
import time
import pytest

# Ensure local project src/ is preferred over other top-level 'src' packages on sys.path
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# Load local src/service.py explicitly to avoid importing a different top-level 'src' from workspace
import importlib.util
service_path = os.path.join(PROJECT_ROOT, 'src', 'service.py')
spec = importlib.util.spec_from_file_location('local_service', service_path)
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


def test_deterministic_preserve_order():
    tags = ["python", "fastapi", "python", "async"]
    res = service.process_aggregate_request(tags, request_id='req1', idempotency_key=None, mode='preserve')
    assert res['tags_csv'] == 'python,fastapi,async'
    assert res['unique_count'] == 3


def test_deterministic_sorted_order():
    tags = ["z", "a", "m", "a"]
    res = service.process_aggregate_request(tags, request_id='req2', idempotency_key=None, mode='sorted')
    assert res['tags_csv'] == 'a,m,z'
    assert res['unique_count'] == 3


def test_idempotency_key_replays_same_response():
    tags = ["one", "two", "two"]
    key = 'idem-123'
    r1 = service.process_aggregate_request(tags, request_id='req3', idempotency_key=key, mode='preserve')
    r2 = service.process_aggregate_request(["one", "two", "two"], request_id='req4', idempotency_key=key, mode='preserve')
    assert r1 == r2


def test_retry_and_circuit_breaker_and_outbox():
    # configure downstream to fail first two times then succeed
    behavior = {'fail_times': 2}
    tags = ["alpha", "beta"]
    result = service.process_aggregate_request(tags, request_id='req5', idempotency_key=None, mode='preserve')

    # first call will experience transient failures but should succeed due to retry
    out = service.send_result_to_downstream(result, request_id='req5', behavior=behavior)
    assert out['status'] == 'ok'

    # now simulate downstream always failing to trip circuit
    behavior_fail = {'throw': True}
    # cause repeated failures to open circuit
    with pytest.raises(RuntimeError):
        # call directly to trigger circuit
        for _ in range(service.CIRCUIT_FAILURE_THRESHOLD):
            service.call_downstream({'x': 1}, behavior=behavior_fail)

    # now the circuit should be open; attempt should raise
    with pytest.raises(RuntimeError):
        service.call_downstream({'x': 2}, behavior=behavior_fail)

    # sending to downstream should enqueue to outbox
    res = service.send_result_to_downstream(result, request_id='req6', behavior=behavior_fail)
    assert res['status'] == 'queued'

    # flush should not send because downstream still throws
    sent = service.outbox_flush(lambda e: service.call_downstream(e, behavior=behavior_fail))
    assert sent == 0


def test_outbox_flush_after_recovery():
    # Simulate events already queued
    _ev = {'request_id': 'queued-1', 'result': {'tags_csv': 'a,b', 'unique_count': 2}}
    service.outbox_enqueue(_ev)

    # now downstream healthy
    behavior_ok = {}
    # circuit breaker may be open from prior tests; wait briefly for it to allow attempts
    time.sleep(getattr(service, 'CIRCUIT_OPEN_SECONDS', 0.1) + 0.01)
    sent = service.outbox_flush(lambda e: service.call_downstream(e, behavior=behavior_ok))
    assert sent >= 1


def test_performance_quick_path():
    # simple perf assertion (p50/p95 not enforced here but measurable)
    tags = [f"tag{i}" for i in range(1000)]
    t0 = time.time()
    res = service.process_aggregate_request(tags, request_id='req_perf', idempotency_key=None, mode='sorted')
    t1 = time.time()
    elapsed = t1 - t0
    # fail if the operation takes longer than 0.5s in this environment
    assert elapsed < 0.5, f"aggregation too slow: {elapsed}s"
    assert res['unique_count'] == 1000
