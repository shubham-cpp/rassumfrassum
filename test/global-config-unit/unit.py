"""Unit tests for rassumfrassum.globalconfig."""

import os
import sys
from pathlib import Path

from rassumfrassum import globalconfig as gc
from rassumfrassum.serverspec import SpecError

tmp = Path(sys.argv[1])
home = Path(os.environ['HOME'])
xdg = Path(os.environ['XDG_CONFIG_HOME']) / 'rassumfrassum'
dotconfig = home / '.config' / 'rassumfrassum'
legacy = home / '.rassumfrassum'
for d in (xdg, dotconfig, legacy):
    d.mkdir(parents=True)

OK = 'version = 1\n[env]\nPATH.prepend = ["{}"]\n'


def raises(want: str, fn, *args, **kw) -> None:
    try:
        fn(*args, **kw)
    except SpecError as e:
        assert str(e) == want, f'\n got: {e}\nwant: {want}'
    else:
        raise AssertionError(f'no error, want {want!r}')


# Lookup: RASS_CONFIG unset -> first dir with rass.toml; none -> none
os.environ.pop('RASS_CONFIG', None)
cfg = gc.load_global_config()
assert (cfg.path, cfg.source) == (None, 'none'), cfg
(legacy / 'rass.toml').write_text(OK.format('/legacy'))
cfg = gc.load_global_config()
assert (cfg.path, cfg.source) == (str(legacy / 'rass.toml'), 'lookup'), cfg
assert cfg.prepend == ['/legacy'] and cfg.append == [], cfg
(dotconfig / 'rass.toml').write_text(OK.format('/dotconfig'))
assert gc.load_global_config().prepend == ['/dotconfig']
(xdg / 'rass.toml').write_text(OK.format('/xdg'))
assert gc.load_global_config().path == str(xdg / 'rass.toml')
# Only one file is read: no merging
assert gc.load_global_config().prepend == ['/xdg']
print('ok lookup order')

# RASS_CONFIG: a file, empty (disabled), missing (error); no_config wins
other = tmp / 'other.toml'
other.write_text(OK.format('/other'))
os.environ['RASS_CONFIG'] = str(other)
cfg = gc.load_global_config()
assert (cfg.path, cfg.source, cfg.prepend) == (
    str(other),
    'RASS_CONFIG',
    ['/other'],
)
cfg = gc.load_global_config(no_config=True)
assert (cfg.path, cfg.source, cfg.prepend) == (None, 'disabled', []), cfg
os.environ['RASS_CONFIG'] = ''
cfg = gc.load_global_config()
assert (cfg.path, cfg.source) == (None, 'disabled'), cfg
os.environ['RASS_CONFIG'] = str(tmp / 'nope.toml')
raises(f'RASS_CONFIG={tmp / "nope.toml"}: no such file', gc.load_global_config)
cfg = gc.load_global_config(no_config=True)  # --no-config wins, no error
assert cfg.source == 'disabled'
print('ok RASS_CONFIG')

# Schema and errors: FILE: key.path: message
f = tmp / 'bad.toml'
os.environ['RASS_CONFIG'] = str(f)
cases = {
    'version = 1\n[env]\nPATH.prepnd = ["/a"]\n': "env.PATH.prepnd: unknown key (did you mean 'prepend'?)",
    'version = 1\nenvv = {}\n': "envv: unknown key (did you mean 'env'?)",
    'version = 1\n[env]\nHOME = "/x"\n': 'env.HOME: unknown key; [env] only holds PATH',
    'version = 1\n[env]\nPATH = "/a"\n': 'env.PATH: expected a table, got a string (use PATH.prepend = [...])',
    'version = 1\n[env]\nPATH.append = "/a"\n': 'env.PATH.append: expected a list of strings, got a string (use a list)',
    'version = 1\n[env]\nPATH.prepend = [1]\n': 'env.PATH.prepend[0]: expected a string, got an integer',
    'version = 2\n': 'version: unsupported value 2; this rass understands version 1',
    '[env]\n': 'version: required; this rass understands version 1',
    'version = 1\nservers = []\n': "servers: unknown key; rass.toml holds only version and [env] (servers belong in a preset)",
    'version = 1\n[env\n': None,  # syntax error: line and column
}
for text, msg in cases.items():
    f.write_text(text)
    try:
        gc.load_global_config()
    except SpecError as e:
        if msg is None:
            assert str(e).startswith(f'{f}: 2:') and 'TOML syntax error' in str(
                e
            ), e
        else:
            assert str(e) == f'{f}: {msg}', f'\n got: {e}\nwant: {f}: {msg}'
    else:
        raise AssertionError(f'no error for {text!r}')
print('ok errors')

# Expansion: ~ and ${env:NAME} in both lists
os.environ['GC_DIR'] = '/from-env'
f.write_text(
    'version = 1\n[env]\nPATH.prepend = ["~/mason/bin", "${env:GC_DIR}/x"]\n'
    'PATH.append = ["~"]\n'
)
cfg = gc.load_global_config()
assert cfg.prepend == [f'{home}/mason/bin', '/from-env/x'], cfg.prepend
assert cfg.append == [str(home)], cfg.append
f.write_text('version = 1\n[env]\nPATH.append = ["${env:GC_UNSET_X}"]\n')
raises(
    f"{f}: env.PATH.append[0]: environment variable 'GC_UNSET_X' is not set",
    gc.load_global_config,
)
print('ok expansion')

# apply: prepend (first first, existing stay), then append (existing stay)
os.environ['PATH'] = '/usr/bin:/bin:/c'
cfg = gc.GlobalConfig(
    path='x',
    source='lookup',
    prepend=['/a', '/b', '/bin'],
    append=['/c', '/d', '/a'],
)
added = gc.apply_global_config(cfg)
assert os.environ['PATH'] == '/a:/b:/usr/bin:/bin:/c:/d', os.environ['PATH']
assert added == {'prepend': ['/a', '/b'], 'append': ['/d']}, added
assert gc.apply_global_config(gc.GlobalConfig(None, 'none')) == {
    'prepend': [],
    'append': [],
}
assert os.environ['PATH'] == '/a:/b:/usr/bin:/bin:/c:/d'
print('ok apply')
