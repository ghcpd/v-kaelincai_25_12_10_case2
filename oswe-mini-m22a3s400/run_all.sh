#!/usr/bin/env bash
set -e
./run_tests.sh
python - <<'PY'
import json
with open('results/summary.json') as f:
    s=json.load(f)
print('Summary:', s)
PY
