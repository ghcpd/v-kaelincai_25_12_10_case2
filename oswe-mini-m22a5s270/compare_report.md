Compare Report (Post-change)

Summary:
- Deterministic ordering: deduplication preserves first-seen order (dict.fromkeys)
- Idempotency: X-Idempotency-Key supported; repeated requests with same key return same response
- Outbox: events buffered; flush endpoint attempts delivery with exponential backoff

Metrics to collect:
- p50/p95 latency (not instrumented here)
- success rate of outbox deliveries
- retry counts per event (available via logs)

Rollout guidance:
- Deploy as v2 behind API gateway
- Shadow traffic: send copies of v1 requests to v2 and compare outputs
- Read-only switch: have v2 read from same DB if any; dual-write/outbox transition
