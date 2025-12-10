OSWE Mini — Greenfield Tag Aggregation (v2)

Overview
- This project demonstrates a greenfield replacement for the legacy Tag Aggregation service.
- Key improvements: deterministic output, idempotency, retry/backoff, circuit-breaker, outbox compensation, structured logging.

How to run
- Windows (PowerShell): ./run_all.ps1
- *nix: ./run_tests.sh

Artifacts
- tests/ tests for core behaviors and failure scenarios
- src/service.py runtime with utilities used in tests
- logs/log_post.txt captured from pytest runs
- results/results_post.json minimal metrics artifact

Design notes
- Deterministic dedup modes: 'preserve' keeps first occurrence; 'sorted' gives canonical alphabetical order.
- Idempotency: callers can provide idempotency_key; v2 keeps consistent responses per key.
- Retry + backoff: simple retry decorator with exponential backoff; used in downstream calls.
- Circuit-breaker: opens after persistent failures and prevents further calls for a short window.
- Outbox: failed downstream deliveries are queued for durable sending (simulated in memory in this demo).

Next steps for production
- Replace in-memory stores with persistent stores (Redis/postgres) for idempotency/outbox.
- Use a robust retry library (tenacity) and a circuit-breaker library or sidecar.
- Add observability: metrics (Prometheus), traces (OpenTelemetry), structured logs to central storage.
- Add acceptance tests and load tests to verify p50/p95 latency targets and SLOs.

Contact
- Senior architecture and delivery engineer (see compare_report.md for rollout guidance).