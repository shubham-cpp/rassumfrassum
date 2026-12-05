"""Check what each toy server saw: env overlay and unset, cwd."""

import os
import sys

from rassumfrassum.test2 import read_record

tmp = os.environ['RASS_TEST_TMP']
failures = []


def env_of(name):
    for obj in read_record(os.path.join(tmp, f'{name}.jsonl')):
        if 'env' in obj:
            return obj['env']
    return None


def cwd_of(name):
    with open(os.path.join(tmp, f'{name}.cwd'), encoding='utf-8') as f:
        return f.read()


want = {
    's1': ({'RASS_T': 'x', 'RASS_UNSET': None}, os.path.join(tmp, 'work')),
    's2': (
        {'RASS_T': None, 'RASS_UNSET': 'present'},
        os.environ['RASS_TEST_CWD'],
    ),
}
for name, (env, cwd) in want.items():
    if env_of(name) != env:
        failures.append(f'{name} env: {env_of(name)!r}, want {env!r}')
    if os.path.realpath(cwd_of(name)) != os.path.realpath(cwd):
        failures.append(f'{name} cwd: {cwd_of(name)!r}, want {cwd!r}')

with open(os.path.join(tmp, 'rass.err'), encoding='utf-8') as f:
    log = f.read()
if 'RASS_T=x' in log or "'RASS_T': 'x'" in log:
    failures.append('an env value was logged')
if 'RASS_T' not in log:
    failures.append('the env keys were not logged at debug')

for f in failures:
    print(f'FAIL: {f}', file=sys.stderr)
sys.exit(1 if failures else 0)
