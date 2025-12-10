#!/usr/bin/env bash
set -euo pipefail

# Run pytest and emit JUnit XML
# Run only the new project's tests to validate the greenfield changes
pytest -q oswe-mini-m22a5s270/tests --junitxml=results/results_post.xml || true
python3 scripts/parse_junit.py results/results_post.xml results/results_post.json

# Print summary
cat results/results_post.json
