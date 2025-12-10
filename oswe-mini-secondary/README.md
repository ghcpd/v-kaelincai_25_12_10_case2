# OSWE: Appointment Service (greenfield prototype)

This repository is a greenfield, minimal yet pragmatic prototype of a robust Appointment scheduling service — focused on the appointment lifecycle and resilient interactions with downstream calendar systems.

Key features demonstrated:
- Deterministic state machine for appointment lifecycle (init → in-progress → success/failure)
- Strong idempotency semantics using idempotency keys
- Retry + backoff for downstream calls (with observability hooks)
- Timeout propagation and circuit breaker simulation
- Saga-like compensation + transactional outbox pattern for 'create appointment' flow
- Structured logging with a request/appointment id and masking rules

Project layout
```
oswe-mini-secondary/
  src/            # v2 runtime code (service + libs)
  mocks/          # mock calendar v2 (immediate/pending/delayed/failure)
  tests/          # integration tests targeting crash points/risks
  data/           # canonical test cases
  logs/           # example logs
  results/        # results_post.json etc.
  requirements.txt
  run_tests.sh
  run_all.sh
  compare_report.md
```

See `tests/` for the automated integration scenarios and `run_tests.sh` for the single-command runner.

Notes: This is a prototype and uses an in-memory store for easier experimentation — easily replaced with Postgres / Redis in production.
