"""What `rass` and `rass check` share: the `--` split of the command
line, the options both take, and the servers and routes that a preset
plus ad-hoc commands give.  Each caller reports errors its own way."""

import argparse
from dataclasses import dataclass, field
from typing import Any

from .frassum import LspLogic
from .preset import Preset, resolve_logic_class, server_origins
from .routing import build_routes
from .serverspec import ServerSpec, normalize_servers
from .strategy import Routes


def parse_server_commands(argv: list[str]) -> tuple[list[str], list[list[str]]]:
    """ARGV split at each '--': rass's own arguments, then one server
    command per non-empty group."""
    groups: list[list[str]] = [[]]
    for arg in argv:
        if arg == '--':
            groups.append([])
        else:
            groups[-1].append(arg)
    return groups[0], [g for g in groups[1:] if g]


# Options of both parsers, with rass's help; `rass check` gives its own
_OPTIONS: dict[str, dict[str, Any]] = {
    '--stream-diagnostics': {
        'action': argparse.BooleanOptionalAction,
        'default': False,
        'help': 'Stream diagnostics as they arrive (default: disabled).',
    },
    '--drop-tardy': {
        'action': 'store_true',
        'help': 'Drop tardy messages instead of re-sending aggregations.',
    },
    '--route': {
        'action': 'append',
        'default': [],
        'metavar': 'FAMILY=TARGET',
        'help': 'Route a feature family (format, rename, hover, ...) or an '
        'extension method to TARGET: a server label, comma-separated '
        'labels, or primary, first, all, none.  Repeatable; wins over '
        "the preset's routes.",
    },
    '--logic-class': {
        'metavar': 'CLASS',
        'help': 'Logic class to use for routing (default: LspLogic).',
    },
    '--no-config': {
        'action': 'store_true',
        'help': 'Read no global rass.toml (env: RASS_CONFIG=FILE reads FILE '
        'instead, RASS_CONFIG= none).',
    },
}


def add_option(
    parser: argparse.ArgumentParser, flag: str, help: str | None = None
) -> None:
    """Add the shared option FLAG to PARSER, with HELP if given."""
    kwargs: dict[str, Any] = dict(_OPTIONS[flag])
    if help is not None:
        kwargs['help'] = help
    parser.add_argument(flag, **kwargs)


@dataclass
class ServerSetup:
    """The preset's server entries, then the ad-hoc commands', with what
    the preset says about them."""

    entries: list = field(default_factory=list)
    origins: list[str] = field(default_factory=list)
    logic_class: type[LspLogic] | None = None  # the preset's
    routes: object = None  # the preset's, raw
    routes_source: str = ''
    language_aliases: dict[str, str] = field(default_factory=dict)

    @classmethod
    def of(
        cls, preset: Preset | None, commands: list[list[str]]
    ) -> 'ServerSetup':
        setup = cls()
        if preset is not None:
            setup = cls(
                list(preset.servers),
                server_origins(preset),
                preset.logic_class,
                preset.routes,
                preset.routes_source,
                preset.language_aliases,
            )
        setup.entries += commands
        setup.origins += [f'CLI server {i}' for i in range(len(commands))]
        return setup

    def choose_logic_class(self, name: str | None) -> type[LspLogic]:
        """--logic-class NAME, else the preset's class, else LspLogic.

        Raise SpecError for a NAME that does not resolve."""
        if name is not None:
            return resolve_logic_class(name)
        return self.logic_class or LspLogic

    def specs(self) -> list[ServerSpec]:
        return normalize_servers(self.entries, origins=self.origins)

    def build_routes(
        self,
        specs: list[ServerSpec],
        cli_routes: list[str],
        logic_class: type[LspLogic],
    ) -> tuple[Routes, list[str]]:
        """The routes and their warnings, once the logic class is final
        and before any launch (SPEC-preset-routing §9)."""
        return build_routes(
            self.routes,
            cli_routes,
            source=self.routes_source,
            labels=[s.label for s in specs],
            logic_class=logic_class,
        )
