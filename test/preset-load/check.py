"""Pure checks of load_preset: Preset object, unique module names,
looks_like_path, path_prepend, logic_class validation."""

import os
import sys
import tempfile

from rassumfrassum.frassum import LspLogic
from rassumfrassum.preset import Preset, load_preset, looks_like_path
from rassumfrassum.serverspec import SpecError

failures: list[str] = []


def check(cond: bool, what: str) -> None:
    if not cond:
        failures.append(what)
        print(f'FAIL: {what}', file=sys.stderr)


here = os.path.dirname(os.path.abspath(__file__))

# Keep the user's ~/.config/rassumfrassum out of the bundled lookup
fake_home = tempfile.mkdtemp(prefix='rass-preset-load-')
os.environ['HOME'] = fake_home
os.environ.pop('XDG_CONFIG_HOME', None)


def p(name: str) -> str:
    return os.path.join(here, name)


# Two files that both define `class Logic` give distinct classes
one = load_preset(p('p1.py'))
two = load_preset(p('p2.py'))
check(isinstance(one, Preset), f'load_preset returns a Preset, got {one!r}')
check(one.servers == [['p1-server']], f'p1 servers: {one.servers!r}')
check(one.path == p('p1.py'), f'p1 path: {one.path!r}')
check(one.path_prepend == [], f'default path_prepend: {one.path_prepend!r}')
c1, c2 = one.logic_class, two.logic_class
check(
    c1 is not None and c2 is not None and c1 is not c2,
    f'distinct classes: {c1!r} {c2!r}',
)
check(
    getattr(c1, 'marker', None) == 'p1' and getattr(c2, 'marker', None) == 'p2',
    'each class keeps its own body (p1 not overwritten by p2)',
)
check(
    c1 is not None
    and c2 is not None
    and c1.__module__ != c2.__module__
    and c1.__module__.startswith('_rass_preset_')
    and c1.__module__ in sys.modules,
    f'unique module names: {getattr(c1, "__module__", None)!r}, '
    f'{getattr(c2, "__module__", None)!r}',
)
check('_preset_module' not in sys.modules, '_preset_module is gone')

# A bundled preset loads too, with no logic_class
bundled = load_preset('basedruff')
check(
    bundled.logic_class is None and len(bundled.servers) == 2,
    f'bundled preset: {bundled!r}',
)

# looks_like_path (F12)
for s, want in [
    ('C:\\x\\y.py', True),
    ('./a', True),
    ('a.py', True),
    ('/abs/p', True),
    ('kate-ts', False),
    ('python', False),
]:
    check(looks_like_path(s) is want, f'looks_like_path({s!r}) is {want}')

# path_prepend: missing entries prepended in order, present ones untouched
saved = os.environ.get('PATH')
try:
    os.environ['PATH'] = os.pathsep.join(['/a', '/usr/bin'])
    pp = load_preset(p('p_path.py'))
    want = os.pathsep.join([os.path.expanduser('~/b'), '/a', '/usr/bin'])
    check(
        os.environ['PATH'] == want,
        f'PATH after prepend: {os.environ["PATH"]!r}',
    )
    check(pp.servers == [['echo', want]], f'servers() saw PATH: {pp.servers!r}')
    check(
        pp.path_prepend == ['~/b', '/a'],
        f'path_prepend kept: {pp.path_prepend!r}',
    )
finally:
    if saved is None:
        os.environ.pop('PATH', None)
    else:
        os.environ['PATH'] = saved

# logic_class() must return an LspLogic subclass
try:
    load_preset(p('p_bad.py'))
    check(False, 'non-LspLogic logic_class() raises SpecError')
except SpecError as e:
    check(
        'p_bad.py' in str(e) and 'LspLogic' in str(e),
        f'bad logic_class text: {e}',
    )

# An unknown preset name is a SpecError naming it
try:
    load_preset('no-such-preset-xyz')
    check(False, 'unknown preset raises SpecError')
except SpecError as e:
    check('no-such-preset-xyz' in str(e), f'unknown preset text: {e}')

check(issubclass(LspLogic, object), 'import sanity')

if failures:
    print(f'{len(failures)} failure(s)', file=sys.stderr)
    sys.exit(1)
print('preset-load: ok')
