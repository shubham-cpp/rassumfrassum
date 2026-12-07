"""Preset loading and management for rassumfrassum."""

import importlib
import importlib.util
import itertools
import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType

from . import frassum
from .docfilter import check_aliases, check_preset_diagnostics
from .frassum import LspLogic
from .serverspec import SpecError

_module_counter = itertools.count()


@dataclass
class Preset:
    """A loaded preset file."""

    servers: list  # raw entries; normalize_servers validates them
    logic_class: type[LspLogic] | None
    path: str = field(compare=False)  # absolute file name
    path_prepend: list[str] = field(default_factory=list)
    # Raw `routes` (None: not declared); main validates them once the
    # logic class and the labels are final (SPEC-preset-routing §9)
    routes: object = None
    routes_source: str = field(default='', compare=False)
    # doc-filters: matching-only languageId aliases
    language_aliases: dict[str, str] = field(default_factory=dict)


# globalconfig.CONFIG_NAME (defined here: globalconfig imports this module)
GLOBAL_CONFIG_NAME = 'rass.toml'


def looks_like_path(s: str) -> bool:
    """Whether S names a preset file rather than a preset name."""
    seps = {'/', os.sep, os.altsep} - {None}
    return any(sep in s for sep in seps) or s.endswith(('.py', '.toml'))


def resolve_logic_class(name: str, what: str = '') -> type[LspLogic]:
    """The logic class a --logic-class NAME means.

    A bare name is looked up in `frassum`; a dotted `pkg.mod.Class` is
    imported.  Anything that is not an LspLogic subclass is a SpecError
    whose text starts with WHAT (default `--logic-class NAME`)."""
    what = what or f'--logic-class {name}'
    if '.' in name:
        module_name, attr = name.rsplit('.', 1)
        try:
            module = importlib.import_module(module_name)
        except ImportError as e:
            raise SpecError(
                f"{what}: cannot import {module_name}: {e}"
            ) from None
    else:
        module, attr = frassum, name
    cls = getattr(module, attr, None)
    if not (isinstance(cls, type) and issubclass(cls, LspLogic)):
        raise SpecError(
            f"{what}: not a subclass of LspLogic"
            + (
                ""
                if cls is not None
                else f" (no {attr!r} in {module.__name__})"
            )
        )
    return cls


def _get_config_dirs() -> list[Path]:
    """
    Get user config directories for rassumfrassum in XDG fallback order.

    Returns list in priority order:
    1. $XDG_CONFIG_HOME/rassumfrassum (if XDG_CONFIG_HOME is set)
    2. ~/.config/rassumfrassum (default XDG location)
    3. ~/.rassumfrassum (legacy/alternative location)
    """
    dirs: list[Path] = []

    # XDG_CONFIG_HOME/rassumfrassum
    if xdg_config := os.environ.get('XDG_CONFIG_HOME'):
        dirs.append(Path(xdg_config) / 'rassumfrassum')

    # ~/.config/rassumfrassum (default XDG)
    home = Path.home()
    dirs.append(home / '.config' / 'rassumfrassum')

    # ~/.rassumfrassum (legacy)
    dirs.append(home / '.rassumfrassum')

    return dirs


def _bundled_dir() -> str:
    presets_spec = importlib.util.find_spec('rassumfrassum.presets')
    if presets_spec is None or presets_spec.origin is None:
        raise SpecError("cannot find the rassumfrassum.presets package")
    return os.path.dirname(presets_spec.origin)


def _find_preset(name_or_path: str) -> str:
    """The absolute file name of preset NAME_OR_PATH."""
    if looks_like_path(name_or_path):
        path = os.path.abspath(os.path.expanduser(name_or_path))
        if not os.path.isfile(path):
            raise SpecError(f"preset file '{name_or_path}' not found")
        return path
    # dict.fromkeys: XDG_CONFIG_HOME is often ~/.config itself
    searched = list(dict.fromkeys([*_get_config_dirs(), Path(_bundled_dir())]))
    for d in searched:
        found = [
            d / f'{name_or_path}{suffix}'
            for suffix in ('.toml', '.py')
            if (d / f'{name_or_path}{suffix}').is_file()
            # the global config, never a preset (SPEC-global-config §1)
            and f'{name_or_path}{suffix}' != GLOBAL_CONFIG_NAME
        ]
        if len(found) > 1:
            raise SpecError(
                f"ambiguous preset '{name_or_path}': both .toml and .py "
                f'in {d}; trash one'
            )
        if found:
            return str(found[0].absolute())
    where = ', '.join(str(d) for d in searched)
    raise SpecError(f"preset '{name_or_path}' not found (searched {where})")


def _import_file(path: str) -> ModuleType:
    """Run the file PATH as a fresh module with a unique name."""
    stem = re.sub(r'\W', '_', Path(path).stem)
    modname = f'_rass_preset_{next(_module_counter)}_{stem}'
    spec = importlib.util.spec_from_file_location(modname, path)
    if spec is None or spec.loader is None:
        raise SpecError(f"cannot load preset from '{path}'")
    module = importlib.util.module_from_spec(spec)
    sys.modules[modname] = module
    spec.loader.exec_module(module)
    return module


def _apply_path_prepend(entries: list[str]) -> None:
    """Prepend ENTRIES to os.environ['PATH'] so the first ends up first.

    An entry already in PATH (exact match after expansion) is left alone."""
    parts = [p for p in os.environ.get('PATH', '').split(os.pathsep) if p]
    new = []
    for entry in entries:
        expanded = os.path.expanduser(entry)
        if expanded not in parts and expanded not in new:
            new.append(expanded)
    if new:
        os.environ['PATH'] = os.pathsep.join(new + parts)


def server_origins(preset: Preset) -> list[str]:
    """Error-message prefixes for PRESET's server entries, one each."""
    if preset.path.endswith('.toml'):
        return [
            f'{preset.path}: servers[{i}]' for i in range(len(preset.servers))
        ]
    where = os.path.basename(preset.path)
    return [
        f'preset {where} servers()[{i}]' for i in range(len(preset.servers))
    ]


def _function(module: ModuleType, name: str, where: str) -> Callable | None:
    """MODULE's NAME, which must be a function if present."""
    fn = getattr(module, name, None)
    if fn is not None and (not callable(fn) or isinstance(fn, type)):
        raise SpecError(
            f"preset {where}: '{name}' must be a function, got {fn!r}"
        )
    return fn


def load_preset(name_or_path: str) -> Preset:
    """
    Load preset by name or file path.

    A NAME_OR_PATH that `looks_like_path` is a file.  Otherwise the name is
    searched for in the user config directories (XDG_CONFIG_HOME, ~/.config,
    ~/.rassumfrassum), then among the bundled presets.

    Raise `SpecError` for a missing preset or an invalid preset value.
    """
    path = _find_preset(name_or_path)
    if path.endswith('.toml'):
        from .tomlpreset import load_toml_preset

        return load_toml_preset(path)
    module = _import_file(path)
    where = os.path.basename(path)

    path_prepend = getattr(module, 'path_prepend', [])
    if not isinstance(path_prepend, (list, tuple)) or not all(
        isinstance(e, str) for e in path_prepend
    ):
        raise SpecError(
            f"preset {where}: 'path_prepend' must be a list of strings, "
            f'got {path_prepend!r}'
        )
    path_prepend = list(path_prepend)
    _apply_path_prepend(path_prepend)

    servers = []
    if servers_fn := _function(module, 'servers', where):
        servers = servers_fn()
        if isinstance(servers, (str, bytes, Mapping)) or not isinstance(
            servers, Iterable
        ):
            raise SpecError(
                f'preset {where}: servers() must return a list, got {servers!r}'
            )
        servers = list(servers)

    logic_class = None
    if lclass_fn := _function(module, 'logic_class', where):
        logic_class = lclass_fn()
        if not (
            isinstance(logic_class, type) and issubclass(logic_class, LspLogic)
        ):
            raise SpecError(
                f'preset {where}: logic_class() must return a subclass of '
                f'LspLogic, got {logic_class!r}'
            )

    # `routes` is a dict or a function returning one; parse_routes
    # rejects anything else.
    routes = getattr(module, 'routes', None)
    if callable(routes):
        routes = routes()

    aliases = getattr(module, 'language_aliases', None)
    if callable(aliases):
        aliases = aliases()
    aliases = (
        {} if aliases is None else check_aliases(aliases, f'preset {where}')
    )
    if hasattr(module, 'diagnostics'):
        check_preset_diagnostics(module.diagnostics, where)

    return Preset(
        servers=servers,
        logic_class=logic_class,
        path=path,
        path_prepend=path_prepend,
        language_aliases=aliases,
        routes=routes,
        routes_source=f'preset {where}',
    )
