"""Check check-logmessage's reports: assert.py DIR"""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

DIR = sys.argv[1]
with open(os.path.join(DIR, 'json.out'), encoding='utf-8') as f:
    r = json.load(f)
    assert not validate_report(r), validate_report(r)
s = {x['label']: x for x in r['servers']}
codes = {(f['code'], f['server'], f['level']): f for f in r['findings']}

err = codes[('SERVER_LOG_ERROR', 's2', 'warn')]
assert 'CHECK-LM-ERR' in err['message'], err
assert 'CHECK-LM-SHOW' in err['message'], err  # showMessage counts too
warn = codes[('SERVER_LOG_WARN', 's2', 'info')]
assert 'CHECK-LM-WARN' in warn['message'], warn
assert not [c for c in codes if c[1] == 's1' and c[0].startswith('SERVER_LOG')]

log = s['s2']['log']
assert len(log) == 200, len(log)  # capped
assert log[:4] == [
    {'type': 1, 'message': 'CHECK-LM-ERR'},  # pristine: no [s2] prefix
    {'type': 2, 'message': 'CHECK-LM-WARN'},
    {'type': 3, 'message': 'CHECK-LM-INFO'},
    {'type': 1, 'message': 'CHECK-LM-SHOW'},
], log[:4]
assert s['s1']['log'] == [], s['s1']['log']

d = s['s1']['diagnostics']
assert d['publishes'] == 2 and d['items'] == 2, d
assert isinstance(d['first_ms'], int), d
assert s['s2']['diagnostics'] == {'publishes': 0, 'items': 0, 'first_ms': None}

with open(os.path.join(DIR, 'human.out'), encoding='utf-8') as f:
    human = f.read()
assert 'CHECK-LM-ERR' in human and 'CHECK-LM-WARN' in human, human
assert 'CHECK-LM-INFO' not in human and 'CHECK-LM-LOG-' not in human, human
assert 'diagnostics: 2 in 2 publish' in human, human
print('ok')
