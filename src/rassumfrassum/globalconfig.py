"""The global config file, rass.toml: PATH for every rass run.

SPEC-global-config.  One file, found through `RASS_CONFIG` or in the
first config directory that has one, holds `version` and
`[env] PATH.prepend` / `PATH.append`.  It is applied before any preset
loads, so a preset's own `path_prepend` still ends up first."""

import os
from dataclasses import dataclass, field

from .preset import GLOBAL_CONFIG_NAME, _apply_path_prepend, _get_config_dirs
from .serverspec import SpecError
from .tomlpreset import Reject, Table, env_schema, load_table

CONFIG_NAME = GLOBAL_CONFIG_NAME
ENV_VAR = 'RASS_CONFIG'

SCHEMA = Table(
    {
        'version': int,
        'env': env_schema(('prepend', 'append')),
        # preset keys get a pointed message instead of a suggestion
        **{
            k: Reject(
                f'unknown key; {CONFIG_NAME} holds only version and [env] '
                f'({k} belong in a preset)'
            )
            for k in ('servers', 'routes', 'logic_class', 'language_aliases')
        },
    }
)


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


def load_global_config(no_config: bool = False) -> GlobalConfig:
    """Find and read the global config; nothing is applied yet.

    Raise `GlobalConfigError` (`FILE: key.path: message`) for a bad file."""
    path, source = find_config(no_config)
    if path is None:
        return GlobalConfig(None, source)
    try:
        data = load_table(path, SCHEMA)
    except SpecError as e:
        raise GlobalConfigError(str(e), path, source) from None
    lists = data.get('env', {}).get('PATH', {})
    return GlobalConfig(
        path, source, lists.get('prepend', []), lists.get('append', [])
    )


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
