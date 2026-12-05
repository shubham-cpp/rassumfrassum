"""TOML presets: a strict transliteration of a preset's Python dict form.

This module reads the file, checks `version` and the key set, expands
`~` and `${env:NAME}`, and turns errors into `FILE: key.path: ...`
messages.  The meaning of every key belongs to its owner (server-spec,
preset-routing, doc-filters), whose validators run on the result."""

import difflib
import re
from typing import Any

from .serverspec import SpecError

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

_POSITION = re.compile(
    r'\s*\(at (?:line (\d+), column (\d+)|end of document)\)$'
)


def unknown_key(where: str, key: str, allowed) -> SpecError:
    """The error for KEY, not among ALLOWED, at key path WHERE."""
    msg = f'{where}: unknown key'
    if hint := difflib.get_close_matches(key, list(allowed), n=1, cutoff=0.6):
        msg += f' (did you mean {hint[0]!r}?)'
    return SpecError(msg)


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
    import tomllib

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


def load_toml(path: str) -> dict[str, Any]:
    """Parse and check the TOML preset at PATH.

    Raise `SpecError` with a `PATH: ` prefix for the first problem."""
    data = _parse(path)
    try:
        _check_top(data)
    except SpecError as e:
        raise SpecError(f'{path}: {e}') from None
    return data
