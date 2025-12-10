#!/usr/bin/env bash
# Run pytest and collect metrics into results/results_post.json and logs/log_post.txt
mkdir -p results logs
pytest -q --maxfail=1 | tee logs/log_post.txt
RET=$?
# produce a minimal results artifact
python - <<'PY'
import json, time
r={'timestamp': time.time(), 'pytest_returncode': ${RET}}
open('results/results_post.json','w').write(json.dumps(r, indent=2))
print('wrote results/results_post.json')
PY
exit ${RET}