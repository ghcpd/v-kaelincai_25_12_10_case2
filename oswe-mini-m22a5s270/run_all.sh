#!/usr/bin/env bash
# One-click fixture: run tests and collect artifacts
set -euo pipefail

./run_tests.sh

# Collect logs and results
mkdir -p results
cp logs/log_post.txt results/ || true

# Generate compare report (placeholder)
python3 - <<'PY'
import json
out = {
  "note": "Manual compare required. See results_post.json for post-change metrics."
}
print(json.dumps(out, indent=2))
PY
