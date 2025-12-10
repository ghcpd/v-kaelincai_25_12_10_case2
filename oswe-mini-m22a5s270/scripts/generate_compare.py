import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
# Support results in both repo root and project results folder
candidates = [
    os.path.join(ROOT, 'results', 'results_pre.json'),
    os.path.join(ROOT, '..', 'results', 'results_pre.json'),
]
pre_path = next((p for p in candidates if os.path.exists(p)), None)
if not pre_path:
    raise FileNotFoundError('results_pre.json not found')

candidates_post = [
    os.path.join(ROOT, 'results', 'results_post.json'),
    os.path.join(ROOT, '..', 'results', 'results_post.json'),
]
post_path = next((p for p in candidates_post if os.path.exists(p)), None)
if not post_path:
    raise FileNotFoundError('results_post.json not found')

pre = json.load(open(pre_path))
post = json.load(open(post_path))

out = {
    'pre': pre,
    'post': post,
    'diff': {
        'passed_delta': post.get('passed', 0) - pre.get('passed', 0),
        'failures_delta': post.get('failures', 0) - pre.get('failures', 0),
    }
}
with open(os.path.join(ROOT, 'results', 'aggregated_metrics.json'),'w') as fh:
    json.dump(out, fh, indent=2)
print('Wrote results/aggregated_metrics.json')
