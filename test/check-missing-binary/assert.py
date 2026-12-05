"""Check check-missing-binary's --json report: assert.py RUN REPORT"""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

run = sys.argv[1]
with open(sys.argv[2], encoding='utf-8') as f:
    report = json.load(f)
    assert not validate_report(report), validate_report(report)
assert report['exit_code'] == 1, report['exit_code']
s1, s2 = report['servers']
codes = [
    (f['code'], f['server'])
    for f in report['findings']
    if f['level'] == 'error'
]

if run == '2':
    # A failed primary: no live session, no promotion
    assert s1['status'] == 'missing', s1
    assert s2['status'] == 'not-started', s2
    assert codes == [('SERVER_BINARY_MISSING', 's1')], codes
    assert s1['init_ms'] is None and s2['init_ms'] is None, report['servers']
    assert all('hover' not in f for f in report['files']), report['files']
else:
    assert s1['status'] == 'ok', s1
    want = {
        '1': ('missing', 'SERVER_BINARY_MISSING'),
        '3': ('not-executable', 'SERVER_NOT_EXECUTABLE'),
        '4': ('launch-error', 'LAUNCH_ERROR'),
    }[run]
    assert s2['status'] == want[0], s2
    assert codes == [(want[1], 's2')], codes
    assert s2['init_ms'] is None, s2

if run in ('1', '2'):
    ((msg, hint),) = [
        (f['message'], f['hint'])
        for f in report['findings']
        if f['code'] == 'SERVER_BINARY_MISSING'
    ]
    for d in os.environ['PATH'].split(os.pathsep):
        assert d in msg, (d, msg)
    # run.sh's HOME has it in ~/.cargo/bin, which is not on PATH
    assert hint and '.cargo/bin/rass-check-no-such-ls' in hint, hint
print(f'run {run}: ok')
