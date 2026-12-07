"""TOML presets: a strict transliteration of a preset's Python dict form.

This module reads the file, checks `version` and the key set, expands
`~` and `${env:NAME}`, and turns errors into `FILE: key.path: ...`
messages.  The meaning of every key belongs to its owner (server-spec,
preset-routing, doc-filters), whose validators run on the result."""

import difflib
import os
import re
import tomllib
from dataclasses import dataclass
from typing import Any

from .docfilter import check_aliases
from .preset import Preset, _apply_path_prepend, resolve_logic_class
from .routing import parse_routes
from .serverspec import SpecError, normalize_servers

VERSION = 1

_PLACEHOLDER = re.compile(r'\$\{([^}]*)\}')
_ENV_REF = re.compile(r'env:([A-Za-z_][A-Za-z0-9_]*)')

_POSITION = re.compile(
    r'\s*\(at (?:line (\d+), column (\d+)|end of document)\)$'
)


# The schema language (SPEC-toml-presets §1, SPEC-global-config §2):
#   a type (str, bool, int, dict)  a value of that type
#   Typed(type, what)              the same, described as WHAT in errors
#   EXPANDED                       a string; `~` and ${env:NAME} expanded
#   OWNER                          anything: its owner's validator checks it
#   [shape]                        a list of SHAPE
#   {str: shape}                   a table with any keys, values SHAPE
#   Table(...)                     a table with only the listed keys
#   Reject(msg)                    a key that is always an error
EXPANDED = 'expanded string'
OWNER = 'owner-validated'


@dataclass(frozen=True)
class Typed:
    type: type
    what: str


@dataclass(frozen=True)
class Reject:
    msg: str


@dataclass(frozen=True)
class Table:
    keys: dict[str, Any]
    # (type, text): TEXT ends the error when the value is a TYPE instead
    hint: tuple[type, str] | None = None
    # replaces the did-you-mean message for an unknown key
    unknown: str | None = None


_KINDS = {
    bool: 'a boolean',
    int: 'an integer',
    float: 'a float',
    str: 'a string',
    list: 'a list',
    dict: 'a table',
}


def _kind(value: Any) -> str:
    """VALUE's TOML type, with an article."""
    return _KINDS.get(type(value), 'a date/time')


def unknown_key(where: str, key: str, allowed) -> SpecError:
    """The error for KEY, not among ALLOWED, at key path WHERE."""
    msg = f'{where}: unknown key'
    if hint := difflib.get_close_matches(key, list(allowed), n=1, cutoff=0.6):
        msg += f' (did you mean {hint[0]!r}?)'
    return SpecError(msg)


def _expect(where: str, value: Any, want: type, what: str, hint: str = ''):
    if not isinstance(value, want):
        raise SpecError(f'{where}: expected {what}, got {_kind(value)}{hint}')
    return value


def _walk(value: Any, shape: Any, at: str, expand: bool) -> Any:
    """VALUE checked against SHAPE at key path AT; EXPANDED leaves are
    expanded if EXPAND.  The first problem raises SpecError."""
    if shape is OWNER:
        return value
    if shape is EXPANDED:
        _expect(at, value, str, 'a string')
        return _expand(at, value) if expand else value
    if isinstance(shape, Typed):
        return _expect(at, value, shape.type, shape.what)
    if isinstance(shape, list):
        strings = shape[0] in (str, EXPANDED)
        what = 'a list of strings' if strings else 'a list of tables'
        hint = ' (use a list)' if strings and isinstance(value, str) else ''
        _expect(at, value, list, what, hint)
        return [
            _walk(v, shape[0], f'{at}[{i}]', expand)
            for i, v in enumerate(value)
        ]
    if isinstance(shape, dict):
        _expect(at, value, dict, 'a table')
        return {
            k: _walk(v, shape[str], f'{at}.{k}', expand)
            for k, v in value.items()
        }
    if isinstance(shape, Table):
        return _walk_table(value, shape, at, expand)
    return _expect(at, value, shape, _KINDS[shape])


def _walk_table(value: Any, shape: Table, at: str, expand: bool) -> Any:
    """Unknown and rejected keys first, in file order; then the values,
    in schema order.  The result keeps the file's key order."""
    hint = ''
    if shape.hint and isinstance(value, shape.hint[0]):
        hint = shape.hint[1]
    _expect(at, value, dict, 'a table', hint)
    sub = {k: f'{at}.{k}' if at else k for k in value}
    for k in value:
        if isinstance(rule := shape.keys.get(k), Reject):
            raise SpecError(f'{sub[k]}: {rule.msg}')
        if k not in shape.keys:
            if shape.unknown:
                raise SpecError(f'{sub[k]}: {shape.unknown}')
            # keys owned elsewhere are allowed, never suggested
            raise unknown_key(
                sub[k],
                k,
                [
                    n
                    for n, r in shape.keys.items()
                    if not isinstance(r, Reject) and r is not OWNER
                ],
            )
    out = {
        k: _walk(value[k], rule, sub[k], expand)
        for k, rule in shape.keys.items()
        if k in value
    }
    return {k: out[k] for k in value}


def env_schema(path_keys: tuple[str, ...], note: str = '') -> Table:
    """`[env]`: only PATH, a table of lists PATH_KEYS."""
    path = Table(
        {k: [EXPANDED] for k in path_keys},
        hint=(str, ' (use PATH.prepend = [...])'),
    )
    return Table(
        {'PATH': path}, unknown=f'unknown key; [env] only holds PATH{note}'
    )


SERVER = Table(
    {
        'name': str,
        'cmd': [EXPANDED],
        'env': {str: EXPANDED},
        'cwd': EXPANDED,
        'optional': bool,
        # doc-filters' keys
        'languages': OWNER,
        'documents': OWNER,
        'exclude': OWNER,
        'diagnostics': OWNER,
    },
    hint=(list, ' (use { cmd = [...] })'),
)

PRESET = Table(
    {
        'version': int,  # checked by load_table
        'servers': [SERVER],
        'env': env_schema(
            ('prepend',), " (use servers[].env for a server's environment)"
        ),
        'routes': dict,
        'language_aliases': dict,
        'logic_class': Typed(str, 'a string (a dotted name)'),
    }
)


def _expand(where: str, s: str) -> str:
    """S with `~` and `${env:NAME}` expanded; errors name key path WHERE.

    `~` only as the whole string or before `/`, and first.  Neither the
    home directory nor substituted values are scanned again."""

    def env(m: re.Match[str]) -> str:
        ref = _ENV_REF.fullmatch(m[1])
        if not ref:
            raise SpecError(f'{where}: only ${{env:NAME}} is supported')
        if (value := os.environ.get(ref[1])) is None:
            raise SpecError(
                f'{where}: environment variable {ref[1]!r} is not set'
            )
        return value

    if s == '~' or s.startswith('~/'):
        return os.path.expanduser('~') + _PLACEHOLDER.sub(env, s[1:])
    return _PLACEHOLDER.sub(env, s)


def _syntax_error(path: str, text: str, e: Exception) -> SpecError:
    """A `FILE: LINE:COL: TOML syntax error: ...` error for tomllib's E.

    Python 3.14+ gives `msg`, `lineno` and `colno`; older versions put
    `(at line N, column M)` or `(at end of document)` at the end of the
    text.  Without a position, use the file's last line, column 1."""
    msg = getattr(e, 'msg', None) or str(e)
    line, col = getattr(e, 'lineno', None), getattr(e, 'colno', None)
    if m := _POSITION.search(msg):
        msg = msg[: m.start()]
        if line is None and m[1]:
            line, col = int(m[1]), int(m[2])
    if line is None or col is None:
        line, col = max(len(text.splitlines()), 1), 1
    return SpecError(f'{path}: {line}:{col}: TOML syntax error: {msg}')


def _parse(path: str) -> dict[str, Any]:
    try:
        with open(path, 'rb') as f:
            raw = f.read()
    except OSError as e:
        raise SpecError(f'{path}: cannot read: {e.strerror or e}') from None
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as e:
        before = raw[: e.start]
        line = before.count(b'\n') + 1
        col = len(before) - (before.rfind(b'\n') + 1) + 1
        raise SpecError(
            f'{path}: {line}:{col}: TOML syntax error: invalid UTF-8'
        ) from None
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise _syntax_error(path, text, e) from None


def load_table(path: str, schema: Table) -> dict[str, Any]:
    """The TOML file PATH, checked against SCHEMA and expanded.

    Raise `SpecError` with a `PATH: ` prefix for the first problem."""
    data = _parse(path)
    try:
        if 'version' not in data:
            raise SpecError(
                f'version: required; this rass understands version {VERSION}'
            )
        v = data['version']
        if type(v) is not int or v != VERSION:
            raise SpecError(
                f'version: unsupported value {v!r}; '
                f'this rass understands version {VERSION}'
            )
        _walk(data, schema, '', expand=False)  # every check before any $
        return _walk(data, schema, '', expand=True)
    except SpecError as e:
        raise SpecError(f'{path}: {e}') from None


def load_toml(path: str) -> dict[str, Any]:
    """The TOML preset at PATH, checked and expanded."""
    return load_table(path, PRESET)


def _check_routes(path: str, routes: dict[str, Any]) -> None:
    """Run preset-routing's shape check on each `[routes]` key.

    Its errors get the `FILE: routes.<key>: ` prefix, once.  Labels are
    checked later, against the final server list (as for `.py`)."""
    for key, value in routes.items():
        try:
            parse_routes({key: value}, source='')
        except SpecError as e:
            msg = str(e).removeprefix(': ').removeprefix(f'route {key!r}')
            raise SpecError(
                f'{path}: routes.{key}: {msg.lstrip(": ")}'
            ) from None


def load_toml_preset(path: str) -> Preset:
    """The `Preset` the TOML file PATH describes.

    Runs the same validators as a `.py` preset before anything else
    happens, then applies `[env] PATH.prepend`."""
    data = load_toml(path)
    routes = data.get('routes')
    if routes is not None:
        _check_routes(path, routes)
    aliases = check_aliases(
        data.get('language_aliases', {}), f'{path}: language_aliases'
    )
    servers = data.get('servers', [])
    normalize_servers(
        servers, origins=[f'{path}: servers[{i}]' for i in range(len(servers))]
    )
    logic_class = None
    if 'logic_class' in data:
        logic_class = resolve_logic_class(
            data['logic_class'], f'{path}: logic_class'
        )
    path_prepend = data.get('env', {}).get('PATH', {}).get('prepend', [])
    _apply_path_prepend(path_prepend)
    return Preset(
        servers=servers,
        logic_class=logic_class,
        path=path,
        path_prepend=path_prepend,
        routes=routes,
        routes_source=f'{path}: routes',
        language_aliases=aliases,
    )
