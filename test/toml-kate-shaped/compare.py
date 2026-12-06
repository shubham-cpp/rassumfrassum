"""The .py and .toml check reports agree on argv, routes and PATH head."""

import json
import sys
from pathlib import Path

from rassumfrassum.test2 import read_record

py, toml = (json.loads(Path(f).read_text()) for f in sys.argv[1:3])
rec_py, rec_toml = sys.argv[3:5]
bin_dir = sys.argv[5]


def argv(report):
    return [
        [s['label'], [a for a in s['cmd'] if '/rec-' not in a]]
        for s in report['servers']
    ]


for r in (py, toml):
    loud = [f for f in r['findings'] if f['level'] in ('warning', 'error')]
    assert not loud, loud
    assert r['exit_code'] == 0, r['exit_code']
    assert [s['label'] for s in r['servers']] == ['pyrefly', 'ruff'], r
assert argv(py) == argv(toml), (argv(py), argv(toml))
for r in (py, toml):  # both launch from the prepended dir
    for s in r['servers']:
        assert s['resolved'] == f'{bin_dir}/{s["cmd"][0]}', s['resolved']
assert py['routes'] and py['routes'] == toml['routes'], (
    py['routes'],
    toml['routes'],
)
paths = [
    next(r for r in read_record(f) if 'env' in r)['env']['PATH']
    for f in (rec_py, rec_toml)
]
assert paths[0] == paths[1], paths
assert paths[0].split(':')[0] == bin_dir, paths[0]
print('ok same argv, routes, PATH head; no warnings')
