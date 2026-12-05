"""Each bad TOML preset gives exactly one SpecError with a key path."""

import re
import sys
from pathlib import Path

from rassumfrassum.serverspec import SpecError
from rassumfrassum.tomlpreset import load_toml

tmp = Path(sys.argv[1])


def error_of(name: str, text: str | bytes) -> str:
    path = tmp / name
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text)
    try:
        load_toml(str(path))
    except SpecError as e:
        msg = str(e)
        prefix = f'{path}: '
        assert msg.startswith(prefix), (name, msg)
        return msg[len(prefix) :]
    raise AssertionError(f'{name}: no error')


def expect(name: str, text: str, want: str) -> None:
    got = error_of(name, text)
    assert got == want, f'{name}:\n  got  {got!r}\n  want {want!r}'
    assert not re.match(r'\d+:\d+: ', got), (name, got)
    print(f'ok {name}')


def expect_syntax(name: str, text: str | bytes) -> tuple[int, int]:
    got = error_of(name, text)
    m = re.match(r'(\d+):(\d+): TOML syntax error: \S', got)
    assert m, f'{name}: {got!r}'
    assert '(at ' not in got, f'{name}: position left in text: {got!r}'
    print(f'ok {name} ({m[1]}:{m[2]})')
    return int(m[1]), int(m[2])


# Syntax errors carry LINE:COL; tomllib's own wording is never asserted.
# More lines after the error, so a last-line fallback cannot pass.
line, _ = expect_syntax(
    'dup.toml', 'version = 1\nversion = 1\n\n[[servers]]\ncmd = ["x"]\n'
)
assert line == 2, line
line, col = expect_syntax('unclosed.toml', 'version = 1\nx = [1,\n  2,\n')
assert line >= 2, line
line, col = expect_syntax('badutf8.toml', b'version = 1\n# ab\xff\n')
assert (line, col) == (2, 5), (line, col)
expect_syntax('nul.toml', 'version = 1\nservers = "\x00"\n')

V = 'this rass understands version 1'
expect(
    'noversion.toml', '[[servers]]\ncmd = ["x"]\n', f'version: required; {V}'
)
expect('v2.toml', 'version = 2\n', f'version: unsupported value 2; {V}')
expect('vstr.toml', 'version = "1"\n', f"version: unsupported value '1'; {V}")
expect(
    'vtrue.toml', 'version = true\n', f'version: unsupported value True; {V}'
)
expect(
    'options.toml', 'version = 1\n[options]\nlog = 1\n', 'options: unknown key'
)
expect('extends.toml', 'version = 1\nextends = "x"\n', 'extends: unknown key')
expect('vars.toml', 'version = 1\n[vars]\na = "b"\n', 'vars: unknown key')
expect(
    'server.toml',
    'version = 1\n[[server]]\ncmd = ["x"]\n',
    "server: unknown key (did you mean 'servers'?)",
)
expect(
    'logic.toml',
    'version = 1\nlogic = "a.B"\n',
    "logic: unknown key (did you mean 'logic_class'?)",
)

# servers[] and [env] shapes (TP-3): key path, no line.
S = 'version = 1\n[[servers]]\ncmd = ["a"]\n'
expect(
    'comand.toml',
    S + '[[servers]]\ncomand = ["b"]\n',
    "servers[1].comand: unknown key (did you mean 'cmd'?)",
)
expect(
    'command.toml',
    'version = 1\n[[servers]]\ncommand = ["b"]\n',
    "servers[0].command: unknown key (did you mean 'cmd'?)",
)
expect(
    'cmdstr.toml',
    'version = 1\n[[servers]]\ncmd = "pyrefly lsp"\n',
    'servers[0].cmd: expected a list of strings, got a string (use a list)',
)
expect(
    'cmdint.toml',
    'version = 1\n[[servers]]\ncmd = ["a", 1]\n',
    'servers[0].cmd[1]: expected a string, got an integer',
)
expect(
    'cmdtable.toml',
    'version = 1\n[[servers]]\ncmd = { a = "b" }\n',
    'servers[0].cmd: expected a list of strings, got a table',
)
expect(
    'name.toml',
    S + 'name = 3\n',
    'servers[0].name: expected a string, got an integer',
)
expect(
    'cwd.toml',
    S + 'cwd = ["x"]\n',
    'servers[0].cwd: expected a string, got a list',
)
expect(
    'optional.toml',
    S + 'optional = "yes"\n',
    'servers[0].optional: expected a boolean, got a string',
)
expect(
    'envstr.toml',
    S + 'env = "A=1"\n',
    'servers[0].env: expected a table, got a string',
)
expect(
    'envval.toml',
    S + 'env = { FOO = 1 }\n',
    'servers[0].env.FOO: expected a string, got an integer',
)
expect(
    'envbool.toml',
    S + 'env.FOO = false\n',
    'servers[0].env.FOO: expected a string, got a boolean',
)
expect(
    'serverslist.toml',
    'version = 1\nservers = [["pyrefly", "lsp"]]\n',
    'servers[0]: expected a table, got a list (use { cmd = [...] })',
)
expect(
    'serversstr.toml',
    'version = 1\nservers = "x"\n',
    'servers: expected a list of tables, got a string',
)
expect(
    'pathappend.toml',
    'version = 1\n[env]\nPATH.append = ["/x"]\n',
    "env.PATH.append: unknown key (did you mean 'prepend'?)",
)
expect(
    'envfoo.toml',
    'version = 1\n[env]\nFOO = "1"\n',
    'env.FOO: unknown key; [env] only holds PATH (use servers[].env for a '
    "server's environment)",
)
expect(
    'pathstr.toml',
    'version = 1\n[env]\nPATH = "/x"\n',
    'env.PATH: expected a table, got a string (use PATH.prepend = [...])',
)
expect(
    'prependstr.toml',
    'version = 1\n[env]\nPATH.prepend = "/x"\n',
    'env.PATH.prepend: expected a list of strings, got a string (use a list)',
)
expect(
    'prependint.toml',
    'version = 1\n[env]\nPATH.prepend = ["/x", 2]\n',
    'env.PATH.prepend[1]: expected a string, got an integer',
)
expect(
    'logicint.toml',
    'version = 1\nlogic_class = 1\n',
    'logic_class: expected a string (a dotted name), got an integer',
)

# Keys owned by doc-filters pass through the shape check (their owner
# validates them), and a well-formed file loads.
good = tmp / 'good.toml'
good.write_text(
    'version = 1\nlogic_class = "a.B"\n[env]\nPATH.prepend = ["/x"]\n'
    '[[servers]]\nname = "s"\ncmd = ["a", "b"]\ncwd = "/"\noptional = true\n'
    'env = { A = "1" }\nlanguages = ["python"]\ndocuments = []\n'
    'exclude = []\ndiagnostics.ignore = []\n'
)
data = load_toml(str(good))
assert data['servers'][0]['languages'] == ['python'], data
print('ok good.toml')
print('all ok')
