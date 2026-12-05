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
print('all ok')
