Greenfield Replacement Design — Appointment Service

1. Executive summary
1.1 Mission: Replace legacy appointment scheduler with a resilient, observable, idempotent, and easily-migratable microservice.
1.2 Key improvements: idempotency keys, outbox pattern, unified state machine, retry/backoff, circuit-breaker, compensation Sagas, structured logging.

2. Missing data & assumptions
2.1 Missing data/assumptions
- Exact traffic profile (qps, p95 p999 latencies) — assume 100 qps baseline, spiky bursts to 1000 qps for planning.
- Database size and retention; we assume <10M appointment rows initially.
- External calendar SLA and contract details — assume eventual consistency and occasional timeouts/failures.
- Authentication/authorization specifics — assume JWTs and role-based access.
- Multitenancy and GDPR/PII requirements — assume at-rest encryption and PII masking in logs.

2.2 Data collection checklist (prior to migration)
- Code: current repository, feature flags, CI/CD runbooks
- Logs: 30-day application, database, and proxy logs (correlate by request ID)
- Traffic: canonical traces (OpenTelemetry), p50/p95/p99 latencies, QPS by endpoint
- DB: schema, snapshots, size, indexes
- Integrations: calendar provider API docs, retry semantics, webhook behavior
- Tests: unit/integration coverage, recorded failing scenarios
- Operational: capacity, SLOs, alerting rules, runbooks

3. Background reconstruction
3.1 Inferred business context
- Core flow: customer requests appointment; service interacts with an external calendar provider to reserve slot; persistent store tracks appointment state; notification triggers on completion.
- Boundaries: API gateway -> Appointment Service -> Calendar Provider -> Notifier
- Dependencies: relational DB, external calendar, message bus for notification

3.2 Core flows & state machine
- init -> provisioned -> confirmed -> notified -> completed | failed | cancelled
- Crash points: network failures contacting calendar, duplicate client requests, slow provider responses, partial commit.

4. Current-state scan & root-cause analysis
Table: Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
- Functionality | Duplicate appointments created under retries | No idempotency key, non-atomic provider reservation + DB commit | Repro script, traces showing duplicate commit
- Performance | High p95 / timeouts during provider outage | Synchronous call without timeouts or circuit breaker | Provider timeouts in logs
- Reliability | Stuck pending records | Missing compensation on provider failure | DB snapshots of pending rows
- Security | Sensitive PII in cleartext logs | Unstructured logs lacking masks | Log samples
- Maintainability | Monolithic deployment with low test coverage | Lack of unit/integration tests, endemic coupling | Repo review, test coverage metrics
- Cost | High cost during retries | No backoff or circuit-breaker causing amplified traffic | Billing spikes correlated with outage windows

High-priority example: Duplicate appointments
- Hypothesis chain: client retries due to timeout → service replays create path → upstream provider eventual success created duplicate → DB committed twice because no idempotent constraint
- Validation: run synthetic test with injected delay and repeated requests with same payload; check DB count
- Short-term fix: add idempotency-key header, enforce unique constraint on (client_id, idempotency_key)
- Long-term: implement outbox and provider reservation as a compensating saga

5. New system design (greenfield)
5.1 Capability boundaries
- API gateway (auth, rate-limiting, request IDs)
- Appointment Service (REST): create, read, update, cancel
- Outbox worker: reliable delivery to calendar provider and notifier
- Event store / DB: appointment store + outbox table
- Observability: structured logs, traces, metrics

5.2 Service decomposition
- api-server (Flask/FastAPI)
- store (SQL with transactional outbox)
- worker (idempotent dispatcher)
- mocks (for dev/test)

5.3 Idempotency & retry strategies
- Require Idempotency-Key for create operations (max 64 chars)
- Server-side unique constraint: (client_id, idempotency_key) indexed
- Retries: exponential backoff with jitter; client-visible Retry-After when overloaded
- Circuit-breaker: open on 5 consecutive downstream failures with cooldown 60s
- Timeout: set 3s for calendar calls; inline fallback to outbox for async completion

5.4 Compensation (Saga / Outbox)
- Create appointment: a) store appointment state + outbox message in single SQL transaction; b) worker reads outbox and calls calendar; on failure > retries send compensation message -> appointment cancelled and client notified.
- Outbox semantics ensure no messages are lost despite process restart.

5.5 Data Model (simplified)
Appointment table
- id: uuid
- client_id: varchar(128)
- requested_time: timestamp
- status: enum(init, provisioned, confirmed, cancelled, failed)
- idempotency_key: varchar(64) UNIQUE
- created_at, updated_at

Outbox table
- id, aggregate_id, type, payload (jsonb), status (pending/sent/failed), attempts, next_retry_at

6. Migration & parallel run
- Shadow writes: dual-write to legacy DB + new DB for 1 week under low volume
- Read routing: read from legacy by default; for new appointments route to new system
- Backfill: export legacy rows and migrate with dedup by idempotency key
- Cutover: switch client traffic to new API endpoint, monitor success rate and latency
- Rollback: freeze writes, replay compensating cancels to new service, switch reads back

7. Testing & Acceptance
7.1 Derived integration tests (≥5)
- Test A: Idempotent creation
- Test B: Retry/backoff with provider transient failure
- Test C: Outbox ensures eventual calendar reservation on worker restart
- Test D: Circuit-breaker opens on repeated failures and avoids cascading
- Test E: Compensation triggers on permanent downstream failure

Each test includes preconditions, steps, expected outcome, observability assertions (logs + metrics)

7.2 Acceptance criteria (sample)
- Given new service behind gateway and synthetic load, when provider fails transiently, then 100% appointments eventually reach 'confirmed' within 120s and no duplicates observed; SLO: 99.9% success on healthy path, 95% on degraded path

8. Operations
- Structured logging: JSON with request_id, appointment_id, client_id (masked), trace_id, severity, friendly_message
- Metrics: counters for success, retries, duplicate_attempts, outbox_pending, circuit_breaker_open
- Alert guidelines: error_rate > 0.5% over 5m or outbox_pending > 100 raise pager

9. Scripts & Runbooks
- run_tests.sh: run all tests and collect logs
- setup.sh: create venv, install deps

Appendix: API JSON Schemas
- POST /v2/appointments
  required: client_id (string, <=128), requested_time (ISO8601), idempotency_key (header)
  response: 201 {appointment_id, status}
  constraints: idempotency_key max 64 chars; requested_time in future


