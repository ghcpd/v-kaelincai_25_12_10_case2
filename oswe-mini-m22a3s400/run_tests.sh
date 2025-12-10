#!/usr/bin/env bash
set -e
pytest -q --maxfail=1 --junitxml=results/results.xml
python - <<'PY'
import json,sys
import xml.etree.ElementTree as ET
root = ET.parse('results/results.xml').getroot()
summary={'tests': int(root.attrib.get('tests',0)), 'failures': int(root.attrib.get('failures',0)), 'errors': int(root.attrib.get('errors',0))}
with open('results/summary.json','w') as f:
    json.dump(summary,f)
print('Results saved to results/summary.json')
PY
