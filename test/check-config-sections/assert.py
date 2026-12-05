"""Asserts for check-config-sections (SPEC-check-command §4)."""

import json
import os
import sys

from rassumfrassum.checkschema import validate_report

d = sys.argv[1]


def read(name):
    with open(os.path.join(d, name), encoding='utf-8') as f:
        return f.read()


def records(name):
    return [json.loads(x) for x in read(name).splitlines()]


def kinds(out):
    (s,) = out['servers']
    return [
        (c['section'], c['answer_kind'], c['answer_keys'])
        for c in s['config_sections']
    ]


r1 = json.loads(read('r1.out'))
assert not validate_report(r1), validate_report(r1)
assert kinds(r1) == [('', 'null', 0), ('a.b', 'null', 0), ('c', 'null', 0)], (
    kinds(r1)
)
codes = [f['code'] for f in r1['findings']]
assert 'CONFIG_ANSWERED_NULL' in codes, codes
(f,) = [f for f in r1['findings'] if f['code'] == 'CONFIG_ANSWERED_NULL']
assert f['server'] == 's1' and f['level'] == 'warn', f
assert 'CHECK-CS-NULL [0, 1, 2]' in f['message'] and f['hint'], f
assert "null for the whole configuration, 'a.b', 'c'," in f['message'], f
assert not any('didChangeConfiguration' in r for r in records('r1.rec'))

r2 = json.loads(read('r2.out'))
assert not validate_report(r2), validate_report(r2)
# '' is the whole object: a, token, plus the overlay's x, y; no 'rass'
assert kinds(r2) == [
    ('', 'object', 4),
    ('a.b', 'scalar', 0),
    ('c', 'null', 0),
], kinds(r2)
(f,) = [f for f in r2['findings'] if f['code'] == 'CONFIG_ANSWERED_NULL']
assert "null for 'c', then" in f['message'], f
assert 'CHECK-CS-NULL [2]' in f['message'], f
rec = records('r2.rec')
(dcc,) = [
    r['didChangeConfiguration'] for r in rec if 'didChangeConfiguration' in r
]
assert dcc['settings']['token'] == 'SECRET-123', dcc
(ans,) = [r['answer'] for r in rec if 'answer' in r]
assert ans[0]['x'] == 1 and 'rass' not in ans[0] and ans[1] == 7, ans

human = read('r2h.out')
assert 'CONFIGURATION' in human and 'a.b: scalar' in human, human
assert 'servers.python.settings' in human, human

for name in ('r1.out', 'r1.err', 'r2.out', 'r2.err', 'r2h.out', 'r2h.err'):
    assert 'SECRET-123' not in read(name), name

for name in ('r3', 'r4'):
    assert read(name + '.out') == '', name
assert 'not JSON' in read('r3.err'), read('r3.err')
err4 = read('r4.err')
assert '--settings-key' in err4 and 'python' in err4, err4
assert 'SECRET-123' not in err4
print('ok')
