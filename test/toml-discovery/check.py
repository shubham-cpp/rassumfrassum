"""Discovery of NAME.toml and NAME.py in the config dirs."""

import json
import os
import subprocess
import sys
from pathlib import Path

from rassumfrassum.preset import _find_preset, load_preset
from rassumfrassum.serverspec import SpecError

tmp = Path(sys.argv[1])
xdg = Path(os.environ['XDG_CONFIG_HOME']) / 'rassumfrassum'
dotconfig = Path(os.environ['HOME']) / '.config' / 'rassumfrassum'
legacy = Path(os.environ['HOME']) / '.rassumfrassum'
for d in (xdg, dotconfig, legacy):
    d.mkdir(parents=True)

TOML = 'version = 1\n[[servers]]\ncmd = ["{}"]\n'
PY = 'def servers():\n    return [["{}"]]\n'


def put(path: Path, server: str) -> Path:
    text = TOML if path.suffix == '.toml' else PY
    path.write_text(text.format(server))
    return path


# The XDG dir beats ~/.config, whichever suffix each has.
put(xdg / 'a.toml', 'xdg')
put(dotconfig / 'a.toml', 'dotconfig')
assert _find_preset('a') == str(xdg / 'a.toml')
assert load_preset('a').servers == [{'cmd': ['xdg']}]
put(xdg / 'b.py', 'xdg')
put(dotconfig / 'b.toml', 'dotconfig')
assert _find_preset('b') == str(xdg / 'b.py')
put(legacy / 'c.toml', 'legacy')
assert _find_preset('c') == str(legacy / 'c.toml')
print('ok config-dir order')

# Both suffixes in the first dir with a match: an error, never a choice.
put(dotconfig / 'd.toml', 'x')
put(dotconfig / 'd.py', 'x')
want = f"ambiguous preset 'd': both .toml and .py in {dotconfig}; trash one"
for fn in (_find_preset, load_preset):
    try:
        fn('d')
    except SpecError as e:
        assert str(e) == want, str(e)
    else:
        raise AssertionError('no ambiguity error')
# ...but only in the first dir with a match.
put(xdg / 'd.py', 'xdg')
assert _find_preset('d') == str(xdg / 'd.py')
print('ok ambiguity')

# A user .toml shadows a bundled .py preset.
put(legacy / 'python.toml', 'mine')
assert _find_preset('python') == str(legacy / 'python.toml')
print('ok user .toml beats bundled .py')

# ./y.toml is a path, not a name.
os.chdir(tmp)
put(tmp / 'y.toml', 'here')
put(xdg / 'y.toml', 'xdg')
assert _find_preset('./y.toml') == str(tmp / 'y.toml')
print('ok ./y.toml is a path')

# Underscore helpers keep today's lookup beside .toml presets.
put(dotconfig / '_mason.py', 'm')
put(dotconfig / 'kate-x.toml', 'k')
assert _find_preset('_mason') == str(dotconfig / '_mason.py')
assert _find_preset('kate-x') == str(dotconfig / 'kate-x.toml')
print('ok _mason')

# rass check NAME resolves the same files.
python = os.environ.get('PYTHON', sys.executable)


def rass(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [python, '-m', 'rassumfrassum', *args],
        capture_output=True,
        text=True,
        timeout=60,
        stdin=subprocess.DEVNULL,
        check=False,
    )


for name, want_path in (
    ('a', xdg / 'a.toml'),
    ('kate-x', dotconfig / 'kate-x.toml'),
):
    report = json.loads(rass('check', '--json', name).stdout)
    assert report['preset']['path'] == str(want_path), report['preset']
out = rass('check', 'd')
assert "ambiguous preset 'd'" not in out.stdout + out.stderr, (
    out
)  # xdg d.py wins
(xdg / 'd.py').unlink()
out = rass('check', 'd')
assert want in out.stdout + out.stderr and out.returncode == 2, out
out = rass('d')
assert want in out.stderr and out.returncode == 2, out
print('ok rass check NAME and rass NAME')
print('all ok')
