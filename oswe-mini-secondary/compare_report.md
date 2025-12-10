# Post-change compare report (prototype)

This file summarizes the test-run results after the greenfield prototype run.

Summary (post-change prototype):

- Tests executed: 5 (all passed)
- p50 latency: 156 ms
- p95 latency: 4,960 ms (one slow test due to timeout scenario)
- Errors: 0

Correctness diff notes:

- The legacy tag service had deterministic failures (non-deterministic outputs). The new appointment service demonstrates determinism (idempotency), retries with backoff, timeout handling, and saga-style failure states.

Rollout guidance:

1. Small canary: run the new service in read-only shadow mode for 1% of traffic to verify production event schemas and observe metrics (idempotency rates, retries, outbox backlog).
2. Dual-write & backfill: for data with existing persistent stores, dual write to new service and legacy until parity is confident; use reconciliation job to backfill missing appointments.
3. Cutover: switch write traffic, monitor key SLOs (success rate, end-to-end latency, retry counts). Be prepared to rollback to legacy if SLO degradation > 5% and failure rate rises.

Instrumentation & monitoring to add for production:
- Request tracing with unique requestId/appointmentId across services
- Metrics: create_attempts, calendar_retries, outbox_pending_count, outbox_failure_count, idempotency_hits
- Alerts: increased outbox backlog, sustained retry rates, circuit-breaker tripped

