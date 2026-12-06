"""Drive rass check with a global rass.toml: check.py TMP"""

import json
import os
import subprocess
import sys
from pathlib import Path

from rassumfrassum.checkschema import validate_report

TMP = Path(sys.argv[1])
HERE = Path(__file__).resolve().parent
SRV = HERE.parent / 'check-ok' / 'server.py'
TOML_OK = sys.version_info >= (3, 11)

A, C = TMP / 'A', TMP / 'C'
for d in (A, C):
    d.mkdir()
# The toy LSP server, found only in A; absolute paths survive the
# systemd env
lsp = A / 'gc-lsp'
lsp.write_text(
    f'#!/bin/sh\nexec "{sys.executable}" "{SRV}" --name gc --lsp-exit "$@"\n'
)
lsp.chmod(0o755)

home, xdg = TMP / 'home', TMP / 'xdg'
cfgdir = xdg / 'rassumfrassum'
cfgdir.mkdir(parents=True)
home.mkdir()
looked_up = cfgdir / 'rass.toml'
looked_up.write_text(
    f'version = 1\n[env]\nPATH.prepend = ["{A}"]\nPATH.append = ["{C}"]\n'
)
other = TMP / 'other.toml'
other.write_text(f'version = 1\n[env]\nPATH.prepend = ["{A}"]\n')
BASE = '/usr/bin:/bin'


def check(*args, rass_config=None, want_rc=0, json_out=True, argv0=None):
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(xdg), PATH=BASE)
    env.pop('RASS_CONFIG', None)
    if rass_config is not None:
        env['RASS_CONFIG'] = rass_config
    cmd = argv0 or [sys.executable, '-m', 'rassumfrassum']
    cmd = [*cmd, 'check', *(['--json'] if json_out else []), *args]
    r = subprocess.run(
        cmd, check=False, env=env, capture_output=True, text=True, timeout=60
    )
    assert r.returncode == want_rc, (args, r.returncode, r.stdout, r.stderr)
    if not json_out:
        return r.stdout
    doc = json.loads(r.stdout)
    assert not validate_report(doc), validate_report(doc)
    return doc


def codes(doc):
    """Codes of the error and warn findings of DOC."""
    return [f['code'] for f in doc['findings'] if f['level'] != 'info']


if TOML_OK:
    # Lookup: the server is found through the config's prepend
    doc = check('--', 'gc-lsp')
    env = doc['env']
    assert env['config'] == {'path': str(looked_up), 'source': 'lookup'}, env
    assert env['path_added_by_config'] == {
        'prepend': [str(A)],
        'append': [str(C)],
    }, env
    assert env['path_before_config'] == ['/usr/bin', '/bin'], env
    assert env['path_before_preset'] == [str(A), '/usr/bin', '/bin', str(C)]
    assert doc['servers'][0]['status'] == 'ok', doc['servers']
    text = check('--', 'gc-lsp', json_out=False)
    assert f'  config: {looked_up}\n' in text, text
    assert f'  PATH added by config: {A}{os.pathsep}{C}\n' in text, text
    print('ok lookup')

    # RASS_CONFIG names the file
    doc = check('--', 'gc-lsp', rass_config=str(other))
    assert doc['env']['config'] == {'path': str(other), 'source': 'RASS_CONFIG'}
    assert doc['env']['path_added_by_config'] == {
        'prepend': [str(A)],
        'append': [],
    }
    print('ok RASS_CONFIG')

    # --path is the base; the config goes on top of it
    doc = check('--path', '/opt/x:/bin', '--', 'gc-lsp')
    assert doc['env']['path_before_config'] == ['/opt/x', '/bin'], doc['env']
    assert doc['env']['path_before_preset'][0] == str(A), doc['env']
    print('ok --path')

    # --env-from-systemd: the systemd PATH is the base; the file is the
    # one named by the environment rass check runs in
    fake = HERE.parent / 'check-env' / 'bin'
    env = dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(xdg))
    env.pop('RASS_CONFIG', None)
    env['PATH'] = f'{fake}{os.pathsep}{BASE}'
    r = subprocess.run(
        [
            sys.executable,
            '-m',
            'rassumfrassum',
            'check',
            '--json',
            '--env-from-systemd',
            '--',
            'gc-lsp',
        ],
        check=False,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    doc = json.loads(r.stdout)
    assert r.returncode == 0, (r.stdout, r.stderr)
    e = doc['env']
    assert e['source'] == 'systemd', e
    assert e['config']['path'] == str(looked_up), e
    assert e['path_before_config'] == ['/rass-check-marker'], e
    assert e['path_before_preset'] == [str(A), '/rass-check-marker', str(C)]
    print('ok --env-from-systemd')

    # A bad file: GLOBAL_CONFIG_ERROR, exit 2, no server launched
    bad = TMP / 'bad.toml'
    bad.write_text('version = 2\n')
    doc = check('--', 'gc-lsp', rass_config=str(bad), want_rc=2)
    assert codes(doc) == ['GLOBAL_CONFIG_ERROR'], doc['findings']
    msg = doc['findings'][0]['message']
    assert (
        msg
        == f'{bad}: version: unsupported value 2; this rass understands version 1'
    ), msg
    assert doc['servers'] == [], doc['servers']
    assert doc['env']['config'] == {'path': str(bad), 'source': 'RASS_CONFIG'}
    doc = check('--', 'gc-lsp', rass_config=str(TMP / 'nope'), want_rc=2)
    assert codes(doc) == ['GLOBAL_CONFIG_ERROR'], doc['findings']
    assert doc['env']['config'] == {
        'path': str(TMP / 'nope'),
        'source': 'RASS_CONFIG',
    }, doc['env']
    # Stopped before the config step: nothing was added (§5).
    assert doc['env']['path_before_preset'] == doc['env']['path_before_config']
    assert doc['env']['path_before_config'], doc['env']
    print('ok errors')

# --no-config (wins over RASS_CONFIG); then no file at all
doc = check('--no-config', '--', 'gc-lsp', rass_config=str(other), want_rc=1)
assert doc['env']['config'] == {'path': None, 'source': 'disabled'}, doc['env']
assert doc['env']['path_added_by_config'] == {'prepend': [], 'append': []}
assert 'SERVER_BINARY_MISSING' in codes(doc), doc['findings']
text = check('--no-config', '--', 'gc-lsp', want_rc=1, json_out=False)
assert '  config: disabled\n' in text and 'PATH added by config' not in text, (
    text
)
looked_up.rename(TMP / 'moved.toml')
text = check('--', 'gc-lsp', want_rc=1, json_out=False)
assert '  config: none\n' in text, text
(TMP / 'moved.toml').rename(looked_up)
print('ok disabled, none')

# Python 3.10 (real or simulated): a warning finding, nothing applied
no_toml = None
if TOML_OK:
    no_toml = [
        sys.executable,
        '-c',
        (
            'import sys; sys.modules["tomllib"] = None\n'
            'from rassumfrassum.main import main\n'
            'sys.argv[0] = "rass"; main()'
        ),
    ]
doc = check('--', 'gc-lsp', want_rc=1, argv0=no_toml)
f = [f for f in doc['findings'] if f['code'] == 'GLOBAL_CONFIG_IGNORED']
assert len(f) == 1 and f[0]['level'] == 'warn', doc['findings']
assert f[0]['message'] == f'{looked_up} ignored: TOML needs Python 3.11+', f
assert doc['env']['config'] == {'path': str(looked_up), 'source': 'lookup'}
assert doc['env']['path_added_by_config'] == {'prepend': [], 'append': []}
print('ok ignored')
