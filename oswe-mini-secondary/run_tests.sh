#!/usr/bin/env bash
# Run all pytest tests and put results in results/results_post.json (simple)
set -euo pipefail
pytest -q --disable-warnings --junitxml=results/results_post.xml
python results/collect_metrics.py
cp results/aggregated_metrics.json results/results_post.json || true
