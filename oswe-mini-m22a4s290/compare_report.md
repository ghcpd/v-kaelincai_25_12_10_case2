Compare Report — Pre vs Post

This is a template report describing how to evaluate the greenfield replacement against legacy.

Sections:
1. Correctness: run canonical test cases from test_data.json and compare outputs (results_pre.json vs results_post.json).
2. Latency: measure p50/p95 for identical workload in both systems. Our demo will record per-call durations in results.
3. Errors/Retry counts: verify retry and outbox counts.
4. Rollout guidance: canary, shadow traffic, dual write verification, rollback plan.

Rollout guidance (high-level):
- Start with shadow mode in staging (v2 receives production traffic but does not affect production state).
- Compare hash(output) and unique_count for many requests. If mismatch rate > 0.01% investigate.
- Gradually enable read-after-write verification and dual-write for non-critical flows.
- Canary 1% traffic for 12 hours, monitor error budget and uniqueness metrics.
- If stable, expand canary percentages incrementally.
- Rollback: disable v2, revert traffic to previous implementation; ensure outbox/executor drains messages.

SLOs (example):
- 99.9% success rate for aggregation within 200ms
- 99.9% idempotency match rate for repeated idempotency-keyed requests
- Retry transparently handles transient failures within 5 seconds and does not alter user-visible response
