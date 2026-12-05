"""`rass check`: run a preset the way an editor would, and report
per server what went wrong (SPEC-check-command).

main(argv) -> int is the whole command: args, env, pre-flight, the
live session (the real run_multiplexer, in-process, with a fake
client), report, cleanup.  Pure helpers are module-level, so
test/check-unit can import them.
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from typing import Any, BinaryIO

from . import __version__
from .logsetup import protect_stdout
from .main import parse_server_commands
from .preset import _find_preset, _get_config_dirs, load_preset
from .serverspec import SpecError

SCHEMA = 'rass-check/1'

# The closed set of finding codes (§7)
FINDING_CODES = frozenset(
    {
        'APPLY_EDIT_REFUSED',
        'CONFIG_ANSWERED_NULL',
        'FILE_SKIPPED',
        'INIT_ERROR',
        'INIT_TIMEOUT',
        'INTERPRETER_MISSING',
        'LAUNCH_ERROR',
        'NO_SERVER_INFO',
        'PRESET_IMPORT_ERROR',
        'PRESET_NOT_FOUND',
        'RASS_EXECUTABLE_MISMATCH',
        'REQUEST_ERROR',
        'REQUEST_TIMEOUT',
        'SERVER_BINARY_MISSING',
        'SERVER_CRASHED',
        'SERVER_LOG_ERROR',
        'SERVER_LOG_WARN',
        'SERVER_NOT_EXECUTABLE',
    }
)

USAGE = (
    'rass check [options] PRESET [FILE ...]\n'
    '       rass check [options] [--files FILE ...] -- cmd1 args '
    '[-- cmd2 args ...]'
)


class UsageError(Exception):
    """Exit 2 (§8)."""


@dataclass
class Finding:
    level: str  # error | warn | info
    code: str
    server: str | None
    message: str
    hint: str | None = None

    def __post_init__(self) -> None:
        assert self.code in FINDING_CODES, self.code
        assert self.level in ('error', 'warn', 'info'), self.level


@dataclass
class Report:
    """Everything check prints, in the rass-check/1 shape."""

    opts: argparse.Namespace
    findings: list[Finding] = field(default_factory=list)
    servers: list[dict[str, Any]] = field(default_factory=list)
    files: list[dict[str, Any]] = field(default_factory=list)
    preset: dict[str, Any] = field(
        default_factory=lambda: {
            'name': None,
            'path': None,
            'logic_class': 'LspLogic',
        }
    )
    env: dict[str, Any] = field(default_factory=dict)
    routes: list[dict[str, Any]] | None = None
    internal_error: str | None = None
    exit_code: int | None = None

    def add(
        self,
        level: str,
        code: str,
        server: str | None,
        message: str,
        hint: str | None = None,
    ) -> None:
        self.findings.append(Finding(level, code, server, message, hint))

    def code(self) -> int:
        """The exit code (§8), unless one was set."""
        if self.exit_code is not None:
            return self.exit_code
        return 1 if any(f.level == 'error' for f in self.findings) else 0

    def to_json(self) -> dict[str, Any]:
        o = self.opts
        return {
            'schema': SCHEMA,
            'exit_code': self.code(),
            'rass': {
                'version': __version__,
                'python': sys.version.split()[0],
                'executable': sys.executable,
                'which_rass': None,
            },
            'preset': self.preset,
            'client': {
                'profile': o.client,
                'max_pending_server_requests': 5
                if o.client == 'kate'
                else None,
            },
            'root': o.root,
            'env': self.env,
            'servers': self.servers,
            'routes': self.routes,
            'files': self.files,
            'findings': [vars(f) for f in self.findings],
            'internal_error': self.internal_error,
        }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog='rass check',
        usage=USAGE,
        description='Run a preset as an editor would and report, per '
        'server, what works and what does not.',
    )
    p.add_argument('preset', nargs='?', help='preset name or path')
    p.add_argument('file', nargs='*', help='files to open (after PRESET)')
    p.add_argument(
        '--root', default=None, metavar='DIR', help='workspace root (cwd)'
    )
    p.add_argument(
        '--client',
        choices=['generic', 'kate'],
        default='generic',
        help='client profile (default: generic)',
    )
    p.add_argument(
        '--settings',
        metavar='FILE',
        help="answers for workspace/configuration: Kate's "
        'lspclient/settings.json, or a plain object',
    )
    p.add_argument(
        '--settings-key',
        metavar='LANG',
        help='which Kate servers.LANG.settings block (default: the '
        'languageId of the first FILE)',
    )
    p.add_argument(
        '--path', metavar='PATHSTR', help='replace PATH before preset import'
    )
    p.add_argument(
        '--env-from-systemd',
        action='store_true',
        help='base env is `systemctl --user show-environment`',
    )
    p.add_argument(
        '--timeout-ms',
        type=int,
        default=20000,
        metavar='N',
        help='initialize timeout (default: 20000)',
    )
    p.add_argument(
        '--settle-ms',
        type=int,
        default=3000,
        metavar='N',
        help='how long to collect after didOpen (default: 3000)',
    )
    p.add_argument(
        '--position',
        metavar='L:C',
        help='1-based position for the hover sample',
    )
    p.add_argument('--json', action='store_true', help='one JSON document')
    p.add_argument(
        '--verbose',
        action='store_true',
        help="rass's log and live server stderr go to stderr",
    )
    p.add_argument(
        '--files',
        nargs='+',
        default=[],
        metavar='FILE',
        help='files to open, in the -- form',
    )
    p.add_argument('--logic-class', metavar='CLASS', help='as for rass')
    p.add_argument(
        '--stream-diagnostics',
        action=argparse.BooleanOptionalAction,
        default=False,
        help='as for rass',
    )
    p.add_argument('--drop-tardy', action='store_true', help='as for rass')
    return p


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[list[str]]]:
    """(options, ad-hoc server commands).  Exit 2 on a usage error and 0
    for --help, both printed before stdout is protected."""
    own, commands = parse_server_commands(argv)
    opts = build_parser().parse_args(own)
    opts.files = [*opts.file, *opts.files]
    opts.root = os.path.abspath(opts.root or os.getcwd())
    if opts.settings is not None and not os.path.isfile(opts.settings):
        print(
            f'rass check: error: --settings {opts.settings}: no such file',
            file=sys.stderr,
        )
        sys.exit(2)
    if opts.preset is None and not commands:
        print(
            f'usage: {USAGE}\nrass check: error: no servers: give a '
            'PRESET or -- cmd ...',
            file=sys.stderr,
        )
        sys.exit(2)
    return opts, commands


def _shadowed_preset() -> str | None:
    """A user preset named check, which `rass check` shadows."""
    for d in _get_config_dirs():
        if (d / 'check.py').is_file():
            return str(d / 'check.py')
    return None


def emit_report(out: BinaryIO, report: Report) -> None:
    """Write REPORT to OUT, the saved protocol stdout (§7)."""
    if report.opts.json:
        text = json.dumps(report.to_json(), indent=2) + '\n'
    else:
        text = human_report(report)
    out.write(text.encode('utf-8', errors='replace'))
    out.flush()


def human_report(report: Report) -> str:
    lines = [f'rass check {__version__}']
    if report.servers:
        lines.append('SERVERS')
        for s in report.servers:
            lines.append(f"  {s['label']}: {s['status']}")
    lines.append('FINDINGS')
    for f in report.findings:
        who = f' [{f.server}]' if f.server else ''
        lines.append(f'  {f.level.upper()} {f.code}{who}: {f.message}')
        if f.hint:
            lines.append(f'    hint: {f.hint}')
    if not report.findings:
        lines.append('  none')
    lines.append(f'RESULT: exit {report.code()}')
    return '\n'.join(lines) + '\n'


def main(argv: list[str]) -> int:
    if shadow := _shadowed_preset():
        print(
            f'rass check: info: the user preset {shadow} is shadowed by '
            'this subcommand; run it as rass ./check.py',
            file=sys.stderr,
        )
    opts, commands = parse_args(argv)
    out = protect_stdout()
    report = Report(opts)
    run(report, commands)
    emit_report(out, report)
    return report.code()


def run(report: Report, commands: list[list[str]]) -> None:
    """Fill REPORT.  The session lands in later steps."""
    opts = report.opts
    entries: list = []
    if opts.preset is not None:
        try:
            path = _find_preset(opts.preset)
        except SpecError as e:
            report.add('error', 'PRESET_NOT_FOUND', None, str(e))
            report.exit_code = 2
            return
        preset = load_preset(path)
        report.preset = {
            'name': opts.preset,
            'path': preset.path,
            'logic_class': (preset.logic_class.__name__)
            if preset.logic_class
            else 'LspLogic',
        }
        entries = list(preset.servers)
    entries += commands
    if not entries:
        print('rass check: error: no servers', file=sys.stderr)
        report.exit_code = 2
