"""Check a rass check --json report: assert.py REPORT RECORD-DIR [no-info]

With no-info, s2 (beta) gave no serverInfo."""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report
from rassumfrassum.test2 import read_record

with open(sys.argv[1], encoding='utf-8') as f:
    text = f.read()
report, end = json.JSONDecoder().raw_decode(text)
assert not text[end:].strip(), f'trailing output after the JSON: {text[end:]!r}'
assert report['schema'] == 'rass-check/1', report['schema']
assert not validate_report(report), validate_report(report)
assert report['routes'] is None, report['routes']  # CK-18: no routes yet
assert report['exit_code'] == 0, report['exit_code']
assert report['routes'] is None, report['routes']
no_info = sys.argv[3:] == ['no-info']
labels = [s['label'] for s in report['servers']]
assert labels == ['s1', 's2'], labels
for s in report['servers']:
    assert s['status'] == 'ok', s
    assert s['returncode'] == 0, s  # exited on 'exit', not killed
    assert isinstance(s['init_ms'], int), s['init_ms']
    assert s['shutdown_ms'] is None or isinstance(s['shutdown_ms'], int), s
    assert s['capabilities']['providers'] == ['hoverProvider'], s
    # The session ran its whole course: initialized, shutdown and exit
    tail = '\n'.join(s['stderr_tail'])
    for marker in ('got notification initialized', 'shutting down', 'stopped'):
        assert marker in tail, (marker, s['stderr_tail'])
errors = [f for f in report['findings'] if f['level'] == 'error']
assert not errors, errors
infos = [s['server_info'] for s in report['servers']]
missing = [
    (f['level'], f['server'])
    for f in report['findings']
    if f['code'] == 'NO_SERVER_INFO'
]
if no_info:
    assert infos == [{'name': 'alpha', 'version': '1.0.0'}, None], infos
    assert missing == [('info', 's2')], missing
else:
    assert [i['name'] for i in infos] == ['alpha', 'beta'], infos
    assert not missing, missing
# The generic profile's sequence reached each server, in order
for name in ('alpha', 'beta'):
    got = [
        m.get('method')
        for m in read_record(os.path.join(sys.argv[2], f'{name}.jsonl'))
        if m.get('dir') == 'in'
    ]
    assert got == ['initialize', 'initialized', 'shutdown', 'exit'], (name, got)
print('ok')
