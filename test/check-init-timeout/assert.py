"""Check check-init-timeout's reports: assert.py DIR"""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report


def load(mode):
    with open(os.path.join(sys.argv[1], f'{mode}.out'), encoding='utf-8') as f:
        r = json.load(f)
        assert not validate_report(r), validate_report(r)
    assert r['exit_code'] == 1, (mode, r['exit_code'])
    return r, {s['label']: s for s in r['servers']}


def finding(r, code, label):
    (f,) = [f for f in r['findings'] if f['code'] == code]
    assert f['server'] == label and f['level'] == 'error', f
    return f


r, s = load('slow2')
assert s['s1']['status'] == 'ok', s['s1']
# The primary answered, so rass's merged reply is awaited past check's
# timer, and s1 gets a graceful shutdown and exit
assert s['s1']['shutdown_ms'] is not None, s['s1']
assert s['s1']['returncode'] == 0, s['s1']
assert s['s2']['status'] == 'timeout', s['s2']
assert s['s2']['init_ms'] is None, s['s2']
assert '1000 ms' in finding(r, 'INIT_TIMEOUT', 's2')['message']
assert not [f for f in r['findings'] if f['code'] == 'INIT_ERROR'], r

r, s = load('err2')
assert s['s1']['status'] == 'ok', s['s1']
assert s['s2']['status'] == 'init-error', s['s2']
msg = finding(r, 'INIT_ERROR', 's2')['message']
assert msg == 'initialize failed: CHECK-IT-INIT-BOOM', msg
assert not [f for f in r['findings'] if f['code'] == 'INIT_TIMEOUT'], r

r, s = load('slow1')
assert s['s1']['status'] == 'timeout', s['s1']
finding(r, 'INIT_TIMEOUT', 's1')
# check stopped the servers itself: no one crashed
assert s['s2']['status'] == 'ok', s['s2']
assert not [f for f in r['findings'] if f['code'] == 'SERVER_CRASHED'], r
assert all('hover' not in f for f in r['files']), r['files']
print('ok')
