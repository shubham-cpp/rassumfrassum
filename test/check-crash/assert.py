"""Check check-crash's --json report: assert.py REPORT"""

import json
import sys

from rassumfrassum.checkschema import validate_report

with open(sys.argv[1], encoding='utf-8') as f:
    report = json.load(f)
    assert not validate_report(report), validate_report(report)
assert report['exit_code'] == 1, report['exit_code']
s1, s2 = report['servers']
assert s2['status'] == 'crashed', s2
assert s2['returncode'] is not None, s2
assert s2['shutdown_ms'] is None, s2  # no reply: it was dead
assert 'MARKER-STDERR' in s2['stderr_tail'], s2['stderr_tail']
assert isinstance(s1['init_ms'], int), s1
assert s1['server_info']['name'] == 'alpha', s1
crashes = [
    f['server'] for f in report['findings'] if f['code'] == 'SERVER_CRASHED'
]
assert crashes == ['s2'], report['findings']
print('ok')
