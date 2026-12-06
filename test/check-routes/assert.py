"""assert.py REPORT HOVER: the --json report's routes hold hover ->
HOVER (comma-separated) and code-action -> default with s2."""

import json
import sys

from rassumfrassum.checkschema import validate_report

with open(sys.argv[1], encoding='utf-8') as f:
    report = json.load(f)
assert not validate_report(report), validate_report(report)
assert report['exit_code'] == 0, report
rows = {r['family']: r for r in report['routes']}
want = sys.argv[2].split(',')
route = 'all' if len(want) == 2 else 's2'
assert rows['hover'] == {'family': 'hover', 'route': route, 'targets': want}, (
    rows
)
assert rows['code-action'] == {
    'family': 'code-action',
    'route': 'default',
    'targets': ['s2'],
}, rows
# Only families someone answers, or that are routed, are listed
assert 'format' not in rows, rows
