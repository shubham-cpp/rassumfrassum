"""Pure checks for serverspec.normalize_servers and default_label."""

import os
import sys

from rassumfrassum.serverspec import (
    LaunchFailed,
    MultiplexerError,
    ServerCrashed,
    ServerLaunchError,
    ServerSpec,
    SpecError,
    default_label,
    normalize_servers,
)

failures: list[str] = []


def check(cond: bool, what: str) -> None:
    if not cond:
        failures.append(what)
        print(f'FAIL: {what}', file=sys.stderr)


def labels(entries, **kw) -> list[str]:
    return [s.label for s in normalize_servers(entries, **kw)]


def spec_error(entries, *, origins=None) -> str:
    """Return the SpecError text for ENTRIES, or '' if none was raised."""
    try:
        normalize_servers(entries, origins=origins)
    except SpecError as e:
        return str(e)
    return ''


# argv and dict entries map to the expected ServerSpecs
specs = normalize_servers(
    [
        ['ty', 'server'],
        {
            'cmd': ('ruff', 'server'),
            'name': 'lint',
            'env': {'A': '1', 'B': None},
            'cwd': '~/proj',
            'optional': True,
        },
    ],
    origins=['CLI server 0', 'CLI server 1'],
)
check(len(specs) == 2, 'two specs')
check(all(isinstance(s, ServerSpec) for s in specs), 'ServerSpec instances')
s0, s1 = specs
check(s0.label == 'ty' and s0.cmd == ('ty', 'server'), f'argv entry: {s0}')
check(
    s0.name is None and not s0.optional and s0.cwd is None,
    f'argv defaults: {s0}',
)
check(dict(s0.env) == {}, f'argv env empty: {s0}')
check(s0.origin == 'CLI server 0', f'origin kept: {s0.origin!r}')
check(s1.label == 'lint' and s1.name == 'lint', f'explicit name: {s1}')
check(s1.cmd == ('ruff', 'server'), f'cmd is a tuple: {s1.cmd!r}')
check(dict(s1.env) == {'A': '1', 'B': None}, f'env overlay: {s1.env!r}')
check(
    s1.cwd == os.path.abspath(os.path.expanduser('~/proj')),
    f'cwd expanded: {s1.cwd!r}',
)
check(os.path.isabs(s1.cwd or ''), 'cwd absolute')
check(s1.optional is True, 'optional kept')
rel = normalize_servers([{'cmd': ['x'], 'cwd': 'sub'}])[0]
check(
    rel.cwd == os.path.join(os.getcwd(), 'sub'),
    f'relative cwd made absolute: {rel.cwd!r}',
)

# Rule 6 examples
check(labels([['ty'], ['ruff']]) == ['ty', 'ruff'], 'ty,ruff')
check(
    labels([['python', 'a'], ['python', 'b'], ['python', 'c']])
    == ['python', 'python#1', 'python#2'],
    'three python',
)
check(
    labels([{'cmd': ['ruff', 'server'], 'name': 'ruff'}, ['ruff', 'server']])
    == ['ruff', 'ruff#1'],
    'explicit ruff then argv ruff',
)
# an explicit name later in the list still takes the bare base
check(
    labels([['ruff', 'server'], {'cmd': ['x'], 'name': 'ruff'}])
    == ['ruff#0', 'ruff'],
    'later explicit name wins the bare base',
)
# a reserved basename is suffixed, not an error
check(labels([['/opt/bin/all']]) == ['all#0'], 'reserved basename suffixed')
check(labels([['/usr/bin/ty', 'x']]) == ['ty'], 'basename of a path')

# SpecError naming the origin
o = ['preset kate-ts.py servers()[0]', 'preset kate-ts.py servers()[1]']
cases = {
    'duplicate name': (
        [{'cmd': ['a'], 'name': 'x'}, {'cmd': ['b'], 'name': 'x'}],
        ['servers()[0]', 'servers()[1]', "'x'"],
    ),
    'reserved All': ([{'cmd': ['a'], 'name': 'All'}], ['servers()[0]', 'All']),
    'bad label a b': (
        [{'cmd': ['a'], 'name': 'a b'}],
        ['servers()[0]', "'a b'"],
    ),
    'bare string': (
        ['ruff server'],
        ['servers()[0]', "argv must be a list, got 'ruff server'"],
    ),
    'bare string cmd': (
        [{'cmd': 'ruff server'}],
        ["argv must be a list, got 'ruff server'"],
    ),
    'empty cmd': ([{'cmd': []}], ['servers()[0]', 'cmd']),
    'empty argv': ([[]], ['servers()[0]']),
    'non-str argv': ([['ruff', 3]], ['servers()[0]']),
    'missing cmd': ([{'name': 'x'}], ['servers()[0]', 'cmd']),
    'non-str env value': (
        [{'cmd': ['a'], 'env': {'A': 1}}],
        ['servers()[0]', "'A'"],
    ),
    'env not mapping': (
        [{'cmd': ['a'], 'env': ['A=1']}],
        ['servers()[0]', 'env'],
    ),
    'optional not bool': (
        [{'cmd': ['a'], 'optional': 'yes'}],
        ['servers()[0]', 'optional'],
    ),
    'optional first': (
        [{'cmd': ['a'], 'optional': True}, ['b']],
        ['servers()[0]', 'optional'],
    ),
    'command typo': (
        [{'command': ['a']}],
        ['servers()[0]', "did you mean 'cmd'"],
    ),
    'future key': (
        [{'cmd': ['ruff', 'server'], 'languages': ['python']}],
        [
            'servers()[0]',
            "key 'languages' is provided by doc-filters, not available yet",
        ],
    ),
    'entry not list': ([42], ['servers()[0]']),
}
for what, (entries, needles) in cases.items():
    text = spec_error(entries, origins=o[: len(entries)])
    check(bool(text), f'{what}: SpecError raised')
    for n in needles:
        check(n in text, f'{what}: {n!r} in {text!r}')

# the duplicate error names both origins
dup = spec_error(
    [{'cmd': ['a'], 'name': 'x'}, {'cmd': ['b'], 'name': 'x'}],
    origins=['CLI server 0', 'CLI server 1'],
)
check('CLI server 0' in dup and 'CLI server 1' in dup, f'both origins: {dup!r}')
# optional on a later entry is fine
check(
    labels([['a'], {'cmd': ['b'], 'optional': True}]) == ['a', 'b'],
    'optional later ok',
)
# default origins still name the entry
check('1' in spec_error([['a'], 'b c']), 'default origin names the index')

# default_label
check(default_label('C:\\x\\Ruff.EXE', windows=True) == 'Ruff', 'windows exe')
check(
    default_label('C:\\x\\tsserver.cmd', windows=True) == 'tsserver',
    'windows cmd',
)
check(default_label('C:\\x\\a.py', windows=True) == 'a.py', 'windows keeps .py')
check(default_label('/usr/bin/ruff', windows=False) == 'ruff', 'posix basename')
check(
    default_label('ruff.exe', windows=False) == 'ruff.exe', 'posix keeps .exe'
)

# exceptions
e = ServerLaunchError(
    label='eslint',
    cmd=('vscode-eslint-language-server', '--stdio'),
    reason='not-found',
    path='/usr/bin:/bin',
)
check(
    str(e)
    == "cannot launch server 'eslint' (vscode-eslint-language-server --stdio): "
    "'vscode-eslint-language-server' not found in PATH=/usr/bin:/bin",
    f'not-found text: {e}',
)
e2 = ServerLaunchError(
    label='x', cmd=('./x',), reason='not-executable', path='/p/x'
)
check(
    str(e2) == "cannot launch server 'x' (./x): '/p/x' is not executable",
    str(e2),
)
e3 = ServerLaunchError(
    label='x', cmd=('x', 'a b'), reason='bad-cwd', cwd='/nope'
)
check(
    str(e3) == "cannot launch server 'x' (x 'a b'): cwd '/nope' does not exist",
    str(e3),
)
e4 = ServerLaunchError(label='x', cmd=('x',), reason='os-error', detail='boom')
check(str(e4) == "cannot launch server 'x' (x): boom", str(e4))
lf = LaunchFailed([e, e4])
check(isinstance(lf, MultiplexerError) and lf.errors == [e, e4], 'LaunchFailed')
check(
    str(lf).splitlines() == [str(e), str(e4)],
    'LaunchFailed: one line per error',
)
sc = ServerCrashed('ruff', 3)
check(isinstance(sc, MultiplexerError), 'ServerCrashed is a MultiplexerError')
check(sc.label == 'ruff' and sc.returncode == 3, 'ServerCrashed fields')
check(ServerCrashed('ruff', None).returncode is None, 'ServerCrashed None rc')

if failures:
    print(f'{len(failures)} failure(s)', file=sys.stderr)
    sys.exit(1)
print('server-spec-normalize: ok')
