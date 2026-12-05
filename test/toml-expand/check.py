"""`~` and `${env:NAME}` expansion in TOML presets, and nowhere else."""

import os
import sys
from pathlib import Path

from rassumfrassum.serverspec import SpecError
from rassumfrassum.tomlpreset import load_toml

tmp = Path(sys.argv[1])
home = os.environ['HOME']
os.environ['FOO'] = '${env:BAR}'  # never re-scanned
os.environ['BAR'] = 'bar'
os.environ['EMPTY'] = ''
os.environ.pop('RASS_TEST_UNSET', None)

good = tmp / 'good.toml'
good.write_text(r"""
version = 1
[env]
PATH.prepend = ["~/bin", "${env:BAR}/bin", "~"]
[[servers]]
cmd = ["~", "~/x", "--tsdk=~/x", "a~/b", "~root/x", "${env:FOO}",
       "pre-${env:BAR}-${env:BAR}-${env:EMPTY}", "$BAR", "${env:BAR"]
cwd = "~/w"
env = { A = "${env:BAR}", B = "~/b", C = "~${env:BAR}" }
languages = ["${env:BAR}", "~"]
exclude = [{ pattern = "~/x/${env:BAR}" }]
""")
data = load_toml(str(good))
s = data['servers'][0]
want_cmd = [
    home,
    f'{home}/x',
    '--tsdk=~/x',
    'a~/b',
    '~root/x',
    '${env:BAR}',
    'pre-bar-bar-',
    '$BAR',
    '${env:BAR',
]
assert s['cmd'] == want_cmd, s['cmd']
assert s['cwd'] == f'{home}/w', s['cwd']
assert s['env'] == {'A': 'bar', 'B': f'{home}/b', 'C': '~bar'}, s['env']
assert data['env']['PATH']['prepend'] == [f'{home}/bin', 'bar/bin', home]
# Patterns, selectors and rules are never expanded.
assert s['languages'] == ['${env:BAR}', '~'], s['languages']
assert s['exclude'] == [{'pattern': '~/x/${env:BAR}'}], s['exclude']
print('ok expansion')

# HOME itself is not re-scanned either.
os.environ['HOME'] = '/h/${env:BAR}'
hm = tmp / 'hm.toml'
hm.write_text('version = 1\n[[servers]]\ncmd = ["~/x"]\n')
assert load_toml(str(hm))['servers'][0]['cmd'] == ['/h/${env:BAR}/x']
os.environ['HOME'] = home
print('ok no rescan of ~')


def error(name: str, text: str, want: str) -> None:
    path = tmp / name
    path.write_text('version = 1\n' + text)
    try:
        load_toml(str(path))
    except SpecError as e:
        assert str(e) == f'{path}: {want}', f'{name}: {e}'
        print(f'ok {name}')
        return
    raise AssertionError(f'{name}: no error')


UNSET = "environment variable 'RASS_TEST_UNSET' is not set"
ONLY = 'only ${env:NAME} is supported'
error(
    'unset.toml',
    '[[servers]]\ncmd = ["a", "${env:RASS_TEST_UNSET}"]\n',
    f'servers[0].cmd[1]: {UNSET}',
)
error(
    'foo.toml',
    '[[servers]]\ncmd = ["a"]\ncwd = "${foo}"\n',
    f'servers[0].cwd: {ONLY}',
)
error(
    'emptyname.toml',
    '[[servers]]\ncmd = ["${env:}"]\n',
    f'servers[0].cmd[0]: {ONLY}',
)
error(
    'envval.toml',
    '[[servers]]\ncmd = ["a"]\nenv.A = "${HOME}"\n',
    f'servers[0].env.A: {ONLY}',
)
error(
    'prepend.toml',
    '[env]\nPATH.prepend = ["/ok", "${env:RASS_TEST_UNSET}/bin"]\n',
    f'env.PATH.prepend[1]: {UNSET}',
)
error(
    'xenv.toml',
    '[[servers]]\ncmd = ["${xenv:BAR}"]\n',
    f'servers[0].cmd[0]: {ONLY}',
)
error(
    'trail.toml',
    '[[servers]]\ncmd = ["${env:BAR x}"]\n',
    f'servers[0].cmd[0]: {ONLY}',
)
error(
    'noenv.toml',
    '[[servers]]\ncmd = ["${:BAR}"]\n',
    f'servers[0].cmd[0]: {ONLY}',
)
# A pattern holding ${...} is not an error: it is never expanded.
ok = tmp / 'pattern.toml'
ok.write_text(
    'version = 1\n[[servers]]\ncmd = ["a"]\nexclude = [{ pattern = "${x}" }]\n'
)
load_toml(str(ok))
print('all ok')
