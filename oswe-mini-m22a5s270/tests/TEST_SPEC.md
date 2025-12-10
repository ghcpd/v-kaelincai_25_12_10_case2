Integration Test Specification

1) Deterministic Output
- Target issue: non-deterministic output ordering
- Preconditions: service up
- Steps: call /aggregate-tags/v2 5 times with same payload
- Expected: all tags_csv identical
- Observability: logs include same request_id pattern, no retries

2) Idempotency
- Target issue: duplicate processing on retries
- Preconditions: service up
- Steps: call /aggregate-tags/v2 twice with same X-Idempotency-Key but different payload
- Expected: second call returns stored response (idempotent)
- Observability: logs show idempotency hit

3) Outbox retry & backoff
- Target: transient downstream failures
- Preconditions: make deliver function fail twice then succeed
- Steps: create event, call outbox/flush
- Expected: event delivered, retry attempts > 1
- Observability: logs show retry attempts and final delivery

4) Timeout propagation & failure handling
- Target: downstream timeout leads to failure after retries
- Preconditions: deliver function always raises TimeoutError
- Steps: create event, flush outbox
- Expected: event marked failed after max retries
- Observability: outbox/flush returns failed list and logs contain errors

5) Healthy path
- Target: ensure no regressions
- Preconditions: no events pending
- Steps: call outbox/flush
- Expected: delivered == [], failed == []
- Observability: empty result

Acceptance Criteria (SLO-like):
- Determinism: 100% of repeated identical requests return identical tags_csv
- Idempotency: 100% of repeated requests with same idempotency key return same response
- Outbox: transient failures resolved within 4 retries 95%+ of the time (simulated here)
