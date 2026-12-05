"""Check check-env-path's --json reports: assert.py OK-REPORT BAD-REPORT"""

import json
import os
import sys

with open(sys.argv[1], encoding='utf-8') as f:
    report = json.load(f)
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
assert os.path.realpath(s1['resolved']) == os.path.join(
    bindir, 'env-path-ls'
), s1

with open(sys.argv[2], encoding='utf-8') as f:
    report = json.load(f)
assert report['exit_code'] == 1, report['exit_code']
(finding,) = report['findings']
assert finding['code'] == 'PRESET_IMPORT_ERROR', finding
assert finding['level'] == 'error', finding
msg = finding['message']
assert msg.endswith('RuntimeError: CHECK-ENV-PATH-BOOM'), msg
assert 'in boom' in msg, msg
assert len(msg.splitlines()) <= 11, msg  # a heading and 10 lines
assert report['servers'] == [], report['servers']
print('ok')
