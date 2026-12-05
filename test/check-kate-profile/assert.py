"""Asserts for check-kate-profile (SPEC-check-command §4 kate column)."""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

d = sys.argv[1]
with open(os.path.join(d, 'rec'), encoding='utf-8') as f:
    rec = [json.loads(line) for line in f]

(init,) = [r['initialize'] for r in rec if 'initialize' in r]
assert 'clientInfo' not in init, init
assert 'workspaceFolders' not in init, init
assert init['rootUri'].startswith('file://') and init['rootPath'], init
caps = init['capabilities']
assert 'general' not in caps, caps
assert caps['workspace'] == {'configuration': True}, caps
assert 'diagnostic' not in caps['textDocument'], caps

replies = {r['reply']: r['msg'] for r in rec if 'reply' in r}
assert replies['r1'] == {'result': None}, replies
assert replies['r2']['error']['code'] == -32601, replies
assert replies['r3'] == {'result': None}, replies
assert replies['r4'] == {'result': {}}, replies

methods = [(r['method'], r['has_id']) for r in rec if 'method' in r]
assert methods[-2:] == [('shutdown', True), ('exit', False)], methods

with open(os.path.join(d, 'out.json'), encoding='utf-8') as f:
    out = json.load(f)
    assert not validate_report(out), validate_report(out)
assert out['client'] == {'profile': 'kate', 'max_pending_server_requests': 5}, (
    out['client']
)
assert out['exit_code'] == 0, out
(s,) = out['servers']
assert s['status'] == 'ok', s
print('ok')
