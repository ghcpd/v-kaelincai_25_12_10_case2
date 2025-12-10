OSWE Mini: Greenfield Tag Aggregation Replacement

Overview:
- Deterministic tag aggregation preserving input order
- Idempotency support via X-Idempotency-Key
- Simple outbox for reliable downstream delivery with retries/backoff
- Tests covering idempotency, retry/backoff, failure handling

How to run:
- Install deps: pip install -r requirements.txt
- Run tests: ./run_tests.sh (or pytest -q)

Artifacts:
- data/: test cases and expected outputs
- tests/: unit and integration tests
- results/: test run artifacts
