OSWE Mini — Greenfield Replacement Design & Test Suite

Overview
- This workspace contains a greenfield replacement reference implementation for an appointment service.
- Purpose: reproduce crash points, demonstrate idempotency, retry/circuit-breaker, outbox/Saga behavior, and provide automated tests and artifacts for rollout guidance.

Quickstart
1. Create virtual env and install dependencies:
   ./setup.sh
2. Run unit and integration tests:
   ./run_tests.sh
3. Start mock calendar service (development):
   python -m mocks.calendar_mock

Structure
- src/: reference implementation with idempotency, outbox pattern and simple scheduler
- mocks/: external systems to simulate failure modes
- tests/: repeatable integration tests
- data/: canonical test payloads
- logs/: runtime logs
- results/: test results and aggregated metrics
- DESIGN.md: architecture, migration plan, and test matrix

Contact: v2 design owner: Senior Architecture & Delivery Engineer

