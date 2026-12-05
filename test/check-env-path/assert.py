"""Check check-env-path's --json reports: assert.py OK-REPORT BAD-REPORT"""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

with open(sys.argv[1], encoding='utf-8') as f:
    report = json.load(f)
    assert not validate_report(report), validate_report(report)
bindir = os.path.realpath(os.path.join(os.path.dirname(__file__), 'bin'))
assert report['exit_code'] == 0, report
env = report['env']
assert env['source'] == 'inherit', env
assert env['path_override'] is True, env
assert env['path_before_preset'] == ['/usr/bin', '/bin'], env
added = [os.path.realpath(d) for d in env['path_added_by_preset']]
assert added == [bindir], env
(s1,) = report['servers']
assert s1['status'] == 'ok', s1
# rass is looked up on the effective PATH, which has none (CK-16)
if not any(os.path.exists(d + '/rass') for d in ('/usr/bin', '/bin')):
    assert report['rass']['which_rass'] is None, report['rass']['which_rass']
    codes = [f['code'] for f in report['findings']]
    assert codes == ['RASS_EXECUTABLE_MISMATCH'], codes
assert os.path.realpath(s1['resolved']) == os.path.join(
    bindir, 'env-path-ls'
), s1

with open(sys.argv[2], encoding='utf-8') as f:
    report = json.load(f)
    assert not validate_report(report), validate_report(report)
assert report['exit_code'] == 1, report['exit_code']
(finding,) = [f for f in report['findings'] if f['level'] != 'info']
assert finding['code'] == 'PRESET_IMPORT_ERROR', finding
assert finding['level'] == 'error', finding
msg = finding['message']
assert msg.endswith('RuntimeError: CHECK-ENV-PATH-BOOM'), msg
assert 'in boom' in msg, msg
assert len(msg.splitlines()) <= 11, msg  # a heading and 10 lines
assert report['servers'] == [], report['servers']
print('ok')
