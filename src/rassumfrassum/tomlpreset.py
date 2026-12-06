"""TOML presets: a strict transliteration of a preset's Python dict form.

This module reads the file, checks `version` and the key set, expands
`~` and `${env:NAME}`, and turns errors into `FILE: key.path: ...`
messages.  The meaning of every key belongs to its owner (server-spec,
preset-routing, doc-filters), whose validators run on the result."""

import difflib
import os
import platform
import re
from typing import Any, TypeVar

from .docfilter import check_aliases
from .preset import Preset, _apply_path_prepend, resolve_logic_class
from .routing import parse_routes
from .serverspec import SpecError, normalize_servers

VERSION = 1

# Top-level keys (spec SPEC-toml-presets §1).
TOP_KEYS = (
    'version',
    'servers',
    'env',
    'logic_class',
    'routes',
    'language_aliases',
)

# Keys of one `[[servers]]` table, and their checkers' expected types.
SERVER_KEYS = ('name', 'cmd', 'env', 'cwd', 'optional')
# Owned by doc-filters; passed through to its validators.
SERVER_OWNER_KEYS = ('languages', 'documents', 'exclude', 'diagnostics')

_PLACEHOLDER = re.compile(r'\$\{([^}]*)\}')
_ENV_REF = re.compile(r'env:([A-Za-z_][A-Za-z0-9_]*)')

_POSITION = re.compile(
    r'\s*\(at (?:line (\d+), column (\d+)|end of document)\)$'
)


def unknown_key(where: str, key: str, allowed) -> SpecError:
    """The error for KEY, not among ALLOWED, at key path WHERE."""
    msg = f'{where}: unknown key'
    if hint := difflib.get_close_matches(key, list(allowed), n=1, cutoff=0.6):
        msg += f' (did you mean {hint[0]!r}?)'
    return SpecError(msg)


def _kind(value: Any) -> str:
    """VALUE's TOML type, with an article."""
    if isinstance(value, bool):
        return 'a boolean'
    if isinstance(value, int):
        return 'an integer'
    if isinstance(value, float):
        return 'a float'
    if isinstance(value, str):
        return 'a string'
    if isinstance(value, list):
        return 'a list'
    if isinstance(value, dict):
        return 'a table'
    return 'a date/time'


_T = TypeVar('_T')


def _expect(
    where: str, value: Any, want: type[_T], what: str, hint: str = ''
) -> _T:
    """VALUE if it is a WANT (described as WHAT), else raise at WHERE."""
    if not isinstance(value, want):
        raise SpecError(f'{where}: expected {what}, got {_kind(value)}{hint}')
    return value


def _expect_strings(where: str, value: Any) -> None:
    """Raise unless VALUE is a list of strings."""
    hint = ' (use a list)' if isinstance(value, str) else ''
    items = _expect(where, value, list, 'a list of strings', hint)
    for i, item in enumerate(items):
        _expect(f'{where}[{i}]', item, str, 'a string')


def _check_server(where: str, entry: Any) -> None:
    hint = ' (use { cmd = [...] })' if isinstance(entry, list) else ''
    table = _expect(where, entry, dict, 'a table', hint)
    for key, value in table.items():
        at = f'{where}.{key}'
        if key == 'cmd':
            _expect_strings(at, value)
        elif key in ('name', 'cwd'):
            _expect(at, value, str, 'a string')
        elif key == 'optional':
            _expect(at, value, bool, 'a boolean')
        elif key == 'env':
            env = _expect(at, value, dict, 'a table')
            for k, v in env.items():
                _expect(f'{at}.{k}', v, str, 'a string')
        elif key not in SERVER_OWNER_KEYS:
            raise unknown_key(at, key, SERVER_KEYS)


def _check_env(env: Any) -> None:
    table = _expect('env', env, dict, 'a table')
    for key, value in table.items():
        if key != 'PATH':
            raise SpecError(
                f'env.{key}: unknown key; [env] only holds PATH '
                "(use servers[].env for a server's environment)"
            )
        hint = ' (use PATH.prepend = [...])' if isinstance(value, str) else ''
        path = _expect('env.PATH', value, dict, 'a table', hint)
        for k, v in path.items():
            if k != 'prepend':
                raise unknown_key(f'env.PATH.{k}', k, ['prepend'])
            _expect_strings('env.PATH.prepend', v)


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


def _expand_all(data: dict[str, Any]) -> None:
    """Expand, in place, exactly cmd[*], cwd, env values, PATH.prepend[*]."""
    for i, server in enumerate(data.get('servers', [])):
        at = f'servers[{i}]'
        if 'cmd' in server:
            server['cmd'] = [
                _expand(f'{at}.cmd[{j}]', a)
                for j, a in enumerate(server['cmd'])
            ]
        if 'cwd' in server:
            server['cwd'] = _expand(f'{at}.cwd', server['cwd'])
        if 'env' in server:
            server['env'] = {
                k: _expand(f'{at}.env.{k}', v) for k, v in server['env'].items()
            }
    path = data.get('env', {}).get('PATH', {})
    if 'prepend' in path:
        path['prepend'] = [
            _expand(f'env.PATH.prepend[{j}]', d)
            for j, d in enumerate(path['prepend'])
        ]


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
    try:  # lazily: Python 3.10 has no tomllib, and .py presets need none
        import tomllib
    except ImportError:
        raise SpecError(
            f'{path}: TOML presets need Python >= 3.11 '
            f'(running {platform.python_version()}); use a .py preset'
        ) from None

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


def _check_top(data: dict[str, Any]) -> None:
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
    for key in data:
        if key not in TOP_KEYS:
            raise unknown_key(key, key, TOP_KEYS)
    if 'servers' in data:
        servers = data['servers']
        _expect('servers', servers, list, 'a list of tables')
        for i, entry in enumerate(servers):
            _check_server(f'servers[{i}]', entry)
    if 'env' in data:
        _check_env(data['env'])
    for key in ('routes', 'language_aliases'):
        if key in data:
            _expect(key, data[key], dict, 'a table')
    if 'logic_class' in data:
        _expect(
            'logic_class', data['logic_class'], str, 'a string (a dotted name)'
        )


def load_toml(path: str) -> dict[str, Any]:
    """Parse and check the TOML preset at PATH.

    Raise `SpecError` with a `PATH: ` prefix for the first problem."""
    data = _parse(path)
    try:
        _check_top(data)
        _expand_all(data)
    except SpecError as e:
        raise SpecError(f'{path}: {e}') from None
    return data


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
