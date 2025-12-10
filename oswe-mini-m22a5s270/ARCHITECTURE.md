1. Clarifications & Missing Data

1.1 Missing data / Assumptions
- Traffic profile (RPS, burstiness) unknown — assume low-to-medium (<=100 RPS) for initial design
- Persistence model: legacy service is stateless; no DB snapshots provided — assume minimal storage needs (idempotency store & outbox)
- Downstream integrations: at least one notifier/consumer exists (mock provided)
- SLA/SLO targets not provided — propose availability 99.9% for v2 during rollout

Collection checklist (minimum):
- Source code + tests (present)
- Runtime logs across instances (collect structured logs with request_id)
- Traffic traces (sampling 1%) and representative requests
- DB snapshots or schema (none present; outbox/inbox design recommended)
- Monitoring metrics (latency, p50/p95, error rates, retry counts)

2. Background reconstruction (inferred)
- Legacy function: aggregate & deduplicate tags then return tags_csv and unique_count
- Bug: uses set for deduplication -> non-deterministic ordering -> unstable contract & cache keys
- Boundaries: HTTP API exposing /aggregate-tags; no DB; synchronous processing; occasional downstream notifications expected
- Dependencies: None external except Python runtime and FastAPI

Uncertainties:
- Whether original API intended to preserve input order or lexicographic order
- Production traffic profile and scale constraints

3. Current-state scan & root-cause analysis

Category | Symptom | Likely Root Cause | Evidence / Needed Evidence
---|---|---|---
Functionality | Non-deterministic tags_csv | Use of set() for dedup leading to unstable iteration order | Code: src/api.py lines using set(); failing tests in KNOWN_ISSUE.md
Reliability | Multi-instance responses differ | PYTHONHASHSEED-induced order differences across processes | Integration test shows differing outputs across seeds
Maintainability | Surprise behavior in tests & cache | Implicit reliance on set ordering; lack of explicit ordering policy | Tests and KNOWN_ISSUE.md
Observability | Limited structured logging | Simple responses but no request_id correlation | src/api.py lacks request_id; new design introduces request_id
Security | No sensitive handling | input may contain secrets; logs can leak tokens | Add masking rules
Cost | Low

High-priority issues & validation:
- Determinism: validate by repeated calls and cross-process checks (use PYTHONHASHSEED)
- Idempotency: absent in legacy; test by repeat with retries (introduce X-Idempotency-Key)

4. New System Design (Greenfield replacement)

4.1 Goals
- Deterministic outputs (preserve insertion order or explicit sort)
- Idempotency support and consistent responses across retries
- Reliable downstream delivery (outbox + retry/backoff)
- Structured logging and observability
- Small, testable components for safe rollout

4.2 Capability boundaries & service decomposition
- Aggregation Service (stateless compute API)
- Idempotency Store (lightweight persistent store; initially in-memory for PoC, migrate to Redis/DB)
- Outbox Service (durable queue; initially in-process queue, migrate to DB table or message queue)
- Delivery Worker (retries with backoff/circuit-breaker)

4.3 Unified state machine
- init -> received -> processed -> outbox_written -> delivered/failed
- Crash points: exceptions during processing (should be idempotent), outbox delivery failures

4.4 Idempotency/Retry/Timeout/Circuit-breaker
- Idempotency via X-Idempotency-Key, persisted response for the key
- Retries: exponential backoff with capped attempts
- Timeouts: request-level timeout; delivery calls have per-call timeouts
- Circuit breaker: open after n consecutive failures to fast-fail downstream calls (not implemented in PoC, recommended)

4.5 Compensation / Saga / Outbox
- Use transactional outbox pattern: write event to durable outbox alongside response; delivery worker reads outbox and attempts async delivery
- For cross-service multi-step operations: add compensating actions for failure cases

4.6 API & Schema (examples)
- POST /aggregate-tags/v2
  Request: {"tags": ["a", "b", "c"], "meta": {...}}
  Headers: X-Idempotency-Key: <optional>
  Response: {"tags_csv": "a,b,c", "unique_count": 3, "request_id": "uuid"}

Field constraints:
- tags: array[string], min_length=1, each string max 256 chars
- tags_csv: comma-separated values with escaping if necessary

4.7 ASCII Architecture

Client --> API Gateway --> Aggregation Service (FastAPI)
                                |-- writes idempotency record
                                |-- writes Outbox event --> Outbox (DB/queue)
                                                      |--> Delivery Worker -> Downstream

4.8 Migration & Parallel Run
- Rollout plan: deploy v2 behind gateway with shadow traffic from v1
- Dual-read: let v2 read identical inputs and compare outputs; log diffs
- Dual-write not necessary for this stateless op, but ensure outbox consumer idempotency
- Rollback: route traffic back to v1; ensure no permanent stateful divergence

5. Testing & Acceptance

5.1 Integration tests (derived)
- Determinism (repeated calls)
- Idempotency (same key returns same response)
- Retry/backoff (transient failure then success)
- Timeout/circuit-breaker (persistent failure -> failed state)
- Outbox reconciliation (events eventually delivered or marked failed)

Each test includes Observability assertions: e.g., logs show request_id, retry counts, outbox state

5.2 Acceptance Criteria (example SLOs)
- Determinism: 100% identical responses across identical inputs in 1000-sample run
- Idempotency: 100% identical responses for repeated requests with same key
- Outbox success rate: 95% of transient failures resolved within 4 retries
- Latency: p95 aggregate endpoint < 100ms for non-blocking path

6. One-click test fixture & artifacts
- run_tests.sh / run_tests.ps1: run test suite and produce results/results_post.json
- scripts/parse_junit.py: parse test xml to JSON
- scripts/generate_compare.py: compare pre/post metrics

7. Observability & Logging
- Structured logs include request_id, masked inputs, outputs, retry counts
- Metrics: aggregations for p50/p95, delivery success rate, retry histogram

8. Recommendations
- Replace set() with deterministic approach (dict.fromkeys or sorted as per spec)
- Add persistent idempotency store (Redis or DB)
- Implement transactional outbox + durable delivery worker
- Add circuit breaker around downstream calls
- Add monitoring & alerting for retry spikes / increased failures

Appendices: test spec, sample JSON payloads (in data/), scripts to run tests and compare results
