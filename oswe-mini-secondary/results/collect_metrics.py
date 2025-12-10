import xml.etree.ElementTree as ET
import json
from pathlib import Path

xml_path = Path(__file__).parent / "results_post.xml"
out_path = Path(__file__).parent / "aggregated_metrics.json"

if not xml_path.exists():
    print("No junit xml found at", xml_path)
    raise SystemExit(1)

root = ET.parse(xml_path).getroot()

tests = []
durations = []
for testcase in root.findall('.//testcase'):
    name = testcase.get('name')
    time = float(testcase.get('time') or 0.0)
    status = 'passed'
    if testcase.find('failure') is not None:
        status = 'failed'
    if testcase.find('error') is not None:
        status = 'error'

    tests.append({'name': name, 'time': time, 'status': status})
    durations.append(time)

metrics = {
    'tests_total': len(tests),
    'tests_passed': sum(1 for t in tests if t['status'] == 'passed'),
    'tests_failed': sum(1 for t in tests if t['status'] != 'passed'),
    'p50_ms': None,
    'p95_ms': None,
    'tests': tests,
}

if durations:
    durations_ms = [d * 1000.0 for d in durations]
    durations_ms.sort()
    import math

    def percentile(arr, p):
        if not arr:
            return None
        k = (len(arr)-1) * (p/100.0)
        f = int(math.floor(k))
        c = int(math.ceil(k))
        if f==c:
            return arr[int(k)]
        d0 = arr[f] * (c-k)
        d1 = arr[c] * (k-f)
        return d0 + d1

    metrics['p50_ms'] = percentile(durations_ms, 50)
    metrics['p95_ms'] = percentile(durations_ms, 95)

out_path.write_text(json.dumps(metrics, indent=2))
print('Wrote', out_path)
