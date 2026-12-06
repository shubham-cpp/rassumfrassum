"""The global config file, rass.toml: PATH for every rass run.

SPEC-global-config.  One file, found through `RASS_CONFIG` or in the
first config directory that has one, holds `version` and
`[env] PATH.prepend` / `PATH.append`.  It is applied before any preset
loads, so a preset's own `path_prepend` still ends up first."""

import importlib.util
import os
from dataclasses import dataclass, field
from typing import Any

from .preset import GLOBAL_CONFIG_NAME, _apply_path_prepend, _get_config_dirs
from .serverspec import SpecError
from .tomlpreset import (
    VERSION,
    _expand,
    _expect,
    _expect_strings,
    _parse,
    unknown_key,
)

CONFIG_NAME = GLOBAL_CONFIG_NAME
ENV_VAR = 'RASS_CONFIG'

TOP_KEYS = ('version', 'env')
PATH_KEYS = ('prepend', 'append')
# Preset keys, which get a pointed message instead of a suggestion
_PRESET_KEYS = ('servers', 'routes', 'logic_class', 'language_aliases')


class GlobalConfigError(SpecError):
    """A config that cannot be used; PATH and SOURCE say which (§5)."""

    def __init__(self, msg: str, path: str | None, source: str):
        super().__init__(msg)
        self.path, self.source = path, source


@dataclass
class GlobalConfig:
    path: str | None
    # 'lookup', 'RASS_CONFIG', 'disabled' or 'none' (§5)
    source: str
    prepend: list[str] = field(default_factory=list)
    append: list[str] = field(default_factory=list)
    # Why a file that exists was not read (Python 3.10), else None
    ignored: str | None = None


def find_config(no_config: bool = False) -> tuple[str | None, str]:
    """The file to read and the source of that choice (§1)."""
    if no_config:
        return None, 'disabled'
    if ENV_VAR in os.environ:
        value = os.environ[ENV_VAR]
        if not value:
            return None, 'disabled'
        path = os.path.abspath(os.path.expanduser(value))
        if not os.path.isfile(path):
            raise GlobalConfigError(
                f'{ENV_VAR}={value}: no such file', path, ENV_VAR
            )
        return path, ENV_VAR
    for d in dict.fromkeys(_get_config_dirs()):
        if (d / CONFIG_NAME).is_file():
            return str((d / CONFIG_NAME).absolute()), 'lookup'
    return None, 'none'


def _check(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """PATH.prepend and PATH.append of DATA, checked and expanded."""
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
        if key in _PRESET_KEYS:
            raise SpecError(
                f'{key}: unknown key; {CONFIG_NAME} holds only version and '
                f'[env] ({key} belong in a preset)'
            )
        if key not in TOP_KEYS:
            raise unknown_key(key, key, TOP_KEYS)
    lists: dict[str, list[str]] = {'prepend': [], 'append': []}
    env = _expect('env', data.get('env', {}), dict, 'a table')
    for key, value in env.items():
        if key != 'PATH':
            raise SpecError(f'env.{key}: unknown key; [env] only holds PATH')
        hint = ' (use PATH.prepend = [...])' if isinstance(value, str) else ''
        path = _expect('env.PATH', value, dict, 'a table', hint)
        for k, entries in path.items():
            at = f'env.PATH.{k}'
            if k not in PATH_KEYS:
                raise unknown_key(at, k, PATH_KEYS)
            _expect_strings(at, entries)
            lists[k] = [_expand(f'{at}[{j}]', e) for j, e in enumerate(entries)]
    return lists['prepend'], lists['append']


def load_global_config(no_config: bool = False) -> GlobalConfig:
    """Find and read the global config; nothing is applied yet.

    Raise `GlobalConfigError` (`FILE: key.path: message`) for a bad file.  On a
    Python without tomllib a file that exists is skipped, with a reason
    in `ignored` (§4)."""
    path, source = find_config(no_config)
    if path is None:
        return GlobalConfig(None, source)
    if importlib.util.find_spec('tomllib') is None:
        return GlobalConfig(
            path,
            source,
            ignored=f'{path} ignored: TOML needs Python 3.11+',
        )
    try:
        data = _parse(path)  # its errors carry the PATH: prefix
        try:
            prepend, append = _check(data)
        except SpecError as e:
            raise SpecError(f'{path}: {e}') from None
    except SpecError as e:
        raise GlobalConfigError(str(e), path, source) from None
    return GlobalConfig(path, source, prepend, append)


def _apply_path_append(entries: list[str]) -> list[str]:
    """Append ENTRIES not already on PATH; return those added."""
    parts = [p for p in os.environ.get('PATH', '').split(os.pathsep) if p]
    new = [e for e in dict.fromkeys(entries) if e not in parts]
    if new:
        os.environ['PATH'] = os.pathsep.join(parts + new)
    return new


def apply_global_config(cfg: GlobalConfig) -> dict[str, list[str]]:
    """Edit os.environ['PATH'] by CFG: prepend, then append (§3).

    Return the entries actually added, as {'prepend': [...],
    'append': [...]}."""
    before = [p for p in os.environ.get('PATH', '').split(os.pathsep) if p]
    _apply_path_prepend(cfg.prepend)
    after = [p for p in os.environ.get('PATH', '').split(os.pathsep) if p]
    prepended = [p for p in after if p not in before]
    return {'prepend': prepended, 'append': _apply_path_append(cfg.append)}
