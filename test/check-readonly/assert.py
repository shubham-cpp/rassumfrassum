"""Asserts for check-readonly (SPEC-check-command §4, SC 11)."""

import json
import os
import sys
from pathlib import Path

from rassumfrassum.checkschema import validate_report

d, fixture = sys.argv[1], sys.argv[2]


def read(name):
    with open(os.path.join(d, name), encoding='utf-8') as f:
        return f.read()


rec = {}
for line in read('rec').splitlines():
    rec.update(json.loads(line))
uri = Path(fixture).as_uri()
assert os.path.realpath(rec['cwd']) == os.path.realpath(fixture), rec
assert rec['rootUri'] == uri, rec
assert rec['edit'] == {
    'applied': False,
    'failureReason': 'rass check is read-only',
}, rec
(folder,) = rec['folders']
assert folder['uri'] == uri, rec

out = json.loads(read('out.json'))
assert not validate_report(out), validate_report(out)
assert out['root'] == fixture, out['root']
(f,) = [f for f in out['findings'] if f['code'] == 'APPLY_EDIT_REFUSED']
assert f['server'] == 's1' and f['level'] == 'warn', f
assert '"Rename" for 2 files' in f['message'], f

assert read('before.sha') == read('after.sha'), 'fixture changed'
assert sorted(os.listdir(fixture)) == ['a.py', 'b.txt'], os.listdir(fixture)
print('ok')
