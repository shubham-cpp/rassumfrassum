"""`rass check`: run a preset the way an editor would, and report
per server what went wrong (SPEC-check-command).

main(argv) -> int is the whole command: args, env, pre-flight, the
live session (the real run_multiplexer, in-process, with a fake
client), report, cleanup.  Pure helpers are module-level, so
test/check-unit can import them.
"""

import argparse
import asyncio
import json
import os
import re
import shutil
import signal
import string
import subprocess
import sys
import time
import traceback
from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, BinaryIO, cast

from . import __version__
from .checkschema import FINDING_CODES, SCHEMA
from .frassum import LspLogic, RouteTargetDead
from .globalconfig import (
    GlobalConfig,
    GlobalConfigError,
    apply_global_config,
    load_global_config,
)
from .json import encode_message, read_message
from .logsetup import protect_stdout
from .main import build_parser as main_parser
from .main import parse_server_commands, resolve_logic_class
from .preset import _find_preset, _get_config_dirs, load_preset, server_origins
from .rassum import (
    DEATH_GRACE_S,
    EXIT_GRACE_S,
    SHUTDOWN_REPLY_TIMEOUT_S,
    SIGNAL_GRACE_S,
    TERM_GRACE_S,
    InferiorProcess,
    kill_groups,
    run_multiplexer,
)
from .routing import build_routes
from .serverspec import (
    LaunchFailed,
    ServerCrashed,
    ServerLaunchError,
    ServerSpec,
    SpecError,
    check_launchable,
    effective_env,
    normalize_servers,
    supported,
)
from .strategy import CAP_METHODS, NO_ROUTES, Routes
from .util import LOG_INFO, LOG_SILENT, set_log_level

# stderr lines kept per server in JSON, and shown in the report
STDERR_TAIL_JSON = 50
STDERR_TAIL_REPORT = 5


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
    which_rass: str | None = None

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
                'which_rass': self.which_rass,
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
        '--no-config',
        action='store_true',
        help='as for rass: read no global rass.toml',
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
    p.add_argument(
        '--route',
        action='append',
        default=[],
        metavar='FAMILY=TARGET',
        help='as for rass',
    )
    return p


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[list[str]]]:
    """(options, ad-hoc server commands).  Exit 2 on a usage error and 0
    for --help, both printed before stdout is protected."""
    own, commands = parse_server_commands(argv)
    opts = build_parser().parse_args(own)
    opts.files = [*opts.file, *opts.files]
    opts.root = os.path.abspath(opts.root or os.getcwd())
    if not os.path.isdir(opts.root):
        print(
            f'rass check: error: --root {opts.root}: not a directory',
            file=sys.stderr,
        )
        sys.exit(2)
    if opts.position is not None:
        line, _, col = opts.position.partition(':')
        if not (line.isdigit() and col.isdigit() and int(line) and int(col)):
            print(
                f'rass check: error: --position {opts.position}: want L:C, '
                '1-based',
                file=sys.stderr,
            )
            sys.exit(2)
        opts.position = (int(line), int(col))
    opts.settings_obj = None
    opts.settings_from = None
    if opts.settings is not None:
        try:
            opts.settings_obj, opts.settings_from = load_settings(
                opts.settings, opts.settings_key, opts.files
            )
        except UsageError as e:
            print(f'rass check: error: --settings {e}', file=sys.stderr)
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
        try:
            tty = os.isatty(out.fileno())
        except (OSError, ValueError):
            tty = False
        colour = tty and not os.environ.get('NO_COLOR')
        text = human_report(report, colour=colour)
    out.write(text.encode('utf-8', errors='replace'))
    out.flush()


def _server_lines(s: dict[str, Any]) -> list[str]:
    head = f"  {s['label']}: {s['status']}"
    info = s['server_info']
    if isinstance(info, dict) and info.get('name'):
        head += f" ({info['name']}"
        head += f" {info['version']})" if info.get('version') else ')'
    times = []
    if s['init_ms'] is not None:
        times.append(f"initialize {s['init_ms']} ms")
    if s['shutdown_ms'] is not None:
        times.append(f"shutdown {s['shutdown_ms']} ms")
    if times:
        head += ', ' + ', '.join(times)
    lines = [head]
    caps = s['capabilities']
    if caps and caps['providers']:
        names = [p.removesuffix('Provider') for p in caps['providers']]
        lines.append(f"    provides: {' '.join(names)}")
    d = s['diagnostics']
    if d['publishes']:
        lines.append(
            f"    diagnostics: {d['items']} in {d['publishes']} "
            f"publish(es), first after {d['first_ms']} ms"
        )
    if s['status'] != 'ok' and s['stderr_tail']:
        lines.append('    stderr:')
        lines += [f'    | {x}' for x in s['stderr_tail'][-STDERR_TAIL_REPORT:]]
    return lines


_SGR = {'bold': '1', 'red': '31', 'green': '32', 'yellow': '33', 'dim': '2'}
_LEVEL_SGR = {'error': 'red', 'warn': 'yellow', 'info': 'dim'}


def _header_lines(report: Report) -> list[str]:
    o, env = report.opts, report.env
    lines = [
        f'rass check {__version__}',
        f'  python: {sys.executable} ({sys.version.split()[0]})',
        f"  rass on PATH: {report.which_rass or 'none'}",
    ]
    if report.preset['path']:
        lines.append(f"  preset: {report.preset['path']}")
    lines.append(f"  logic class: {report.preset['logic_class']}")
    lines.append(f'  root: {o.root}')
    client = 'generic'
    if o.client == 'kate':
        client = 'kate 26.08.3 (max 5 pending server requests)'
    lines.append(f'  client: {client}')
    if env:
        source = env['source']
        if env.get('path_override'):
            source += ', PATH from --path'
        lines.append(f'  env: {source}')
        if config := env.get('config'):
            lines.append(f"  config: {config['path'] or config['source']}")
        by_config = env.get('path_added_by_config') or {}
        if added := [
            *by_config.get('prepend', []),
            *by_config.get('append', []),
        ]:
            lines.append(f'  PATH added by config: {os.pathsep.join(added)}')
        if added := env.get('path_added_by_preset'):
            lines.append(f"  PATH added by preset: {os.pathsep.join(added)}")
    return lines


def human_report(report: Report, colour: bool = False) -> str:
    def paint(text: str, *names: str) -> str:
        if not colour:
            return text
        codes = ';'.join(_SGR[n] for n in names)
        return f'\x1b[{codes}m{text}\x1b[0m'

    lines = _header_lines(report)
    if report.servers:
        lines.append(paint('SERVERS', 'bold'))
        for s in report.servers:
            first, *rest = _server_lines(s)
            label, _, tail = first.partition(': ')
            status, sep, more = tail.partition(' ')
            status = paint(status, 'green' if status == 'ok' else 'red')
            lines.append(f'{label}: {status}{sep}{more}')
            lines.extend(rest)
    if asked := [s for s in report.servers if s['config_sections']]:
        lines.append(paint('CONFIGURATION', 'bold'))
        lines.append(f'  settings: {report.opts.settings_from or "none"}')
        for s in asked:
            lines.append(f"  {s['label']} asked:")
            seen: dict[str, int] = {}  # a server asks again per folder/file
            for c in s['config_sections']:
                n = c['answer_keys']
                keys = (
                    f" ({n} key{'s' if n != 1 else ''})"
                    if c['answer_kind'] in ('object', 'array')
                    else ''
                )
                line = f"    {c['section'] or '(whole)'!s}: {c['answer_kind']}{keys}"
                seen[line] = seen.get(line, 0) + 1
            lines += [f'{k} (x{n})' if n > 1 else k for k, n in seen.items()]
    if report.files:
        lines.append(paint('FILES', 'bold'))
        for f in report.files:
            lines.extend(_file_lines(f))
    if report.routes is not None:
        lines.append(paint('ROUTES', 'bold'))
        lines.extend(_route_lines(report.routes) or ['  none'])
    lines.append(paint('FINDINGS', 'bold'))
    for f in report.findings:
        who = f' [{f.server}]' if f.server else ''
        first, *more = f.message.splitlines() or ['']
        level = paint(f.level.upper(), _LEVEL_SGR[f.level])
        lines.append(f'  {level} {f.code}{who}: {first}')
        lines += [f'    {line}' for line in more]
        if f.hint:
            lines.append(f'    hint: {f.hint}')
    if not report.findings:
        lines.append('  none')
    code = report.code()
    result = f'RESULT: exit {code}'
    lines.append(paint(result, 'bold', 'green' if code == 0 else 'red'))
    return '\n'.join(lines) + '\n'


def _file_lines(f: dict[str, Any]) -> list[str]:
    head = f'  {f["path"]} ({f["language_id"]})'
    if f['position'] is None:
        return [f'{head}: no hover sample']
    line, col = f['position']
    out = [f'{head}, hover at {line}:{col}']
    for h in f['hover']:
        what = h['kind']
        if h['chars'] is not None:
            what += f' ({h["chars"]} chars)'
        if h['ms'] is not None:
            what += f', {h["ms"]} ms'
        out.append(f'    {h["server"]}: {what}')
    return out


CODE_ACTION = 'textDocument/codeAction'


def route_rows(logic: LspLogic, routes: Routes) -> list[dict[str, Any]]:
    """The ROUTES rows (§5.3): per family, the configured route (or
    'default') and the targets `select_targets` picks with params None,
    from the capabilities recorded at initialize; `code` for a family
    the logic class intercepts.  Families nobody serves and nothing
    routes are left out.  Then one row per `code-action[KIND]` (with
    `only: [KIND]`) and per routed extension method."""
    rows = getattr(routes, 'rows', None)
    configured = dict(rows()) if rows is not None else {}

    def targets(method: str, params: Any) -> list[str]:
        spec = logic.method_spec(method)
        cands = logic.candidates(method, spec, params)
        try:
            return [
                s.label
                for s in logic.select_targets(method, spec, cands, params)
            ]
        except RouteTargetDead:
            return []

    out: list[dict[str, Any]] = []
    listed: set[str] = set()
    for method in dict.fromkeys(CAP_METHODS.values()):
        family = logic.method_spec(method).family
        if family is None or family in listed:
            continue
        listed.add(family)
        route = configured.get(family, 'default')
        got: list[str] | str = (
            'code' if family in logic.intercepts else targets(method, None)
        )
        if got or family in configured:
            out.append({'family': family, 'route': route, 'targets': got})
    for key, route in configured.items():
        if key in listed:
            continue
        if key.startswith('code-action[') and key.endswith(']'):
            kind = key[len('code-action[') : -1]
            ctx = {'diagnostics': [], 'only': [kind]} if kind != '*' else {}
            got = targets(CODE_ACTION, {'context': ctx})
        else:  # an extension method
            got = targets(key, None)
        out.append({'family': key, 'route': route, 'targets': got})
    return out


def _route_lines(rows: list[dict[str, Any]]) -> list[str]:
    out = []
    for r in rows:
        t = r['targets']
        shown = t if isinstance(t, str) else ', '.join(t) or '(none)'
        out.append(f"  {r['family']}: {r['route']} -> {shown}")
    return out


def routes_section_wanted(preset_routes: object, cli_routes: object) -> bool:
    """Show ROUTES only when the preset declares `routes` or `--route`
    is given (§5.3, D-12); the logic class's `routes` attribute is not
    the gate.  The rows are preset-routing's (PR-14)."""
    return preset_routes is not None or bool(cli_routes)


def main(argv: list[str]) -> int:
    if shadow := _shadowed_preset():
        print(
            f'rass check: info: the user preset {shadow} is shadowed by '
            'this subcommand; run it as rass ./check.py',
            file=sys.stderr,
        )
    opts, commands = parse_args(argv)
    set_log_level(LOG_INFO if opts.verbose else LOG_SILENT)
    out = protect_stdout()
    report = Report(opts)
    try:
        signum = asyncio.run(run(report, commands))
        if signum:
            return 128 + signum  # no report after a signal (§6)
        check_rass_on_path(report)
    except Exception as e:  # noqa: BLE001 (check's own bug: exit 3, §8)
        traceback.print_exc(file=sys.stderr)
        print(
            'rass check: internal error (a bug in rass check)', file=sys.stderr
        )
        report.internal_error = ''.join(
            traceback.format_exception_only(type(e), e)
        ).strip()
        report.exit_code = 3
        if not opts.json:
            return 3
    emit_report(out, report)
    return report.code()


def _interpreter_of(script: str) -> str | None:
    """The #! interpreter of SCRIPT, or None."""
    try:
        with open(script, 'rb') as f:
            head = f.read(256)
    except OSError:
        return None
    if not head.startswith(b'#!'):
        return None
    line = head[2:].split(b'\n', 1)[0].strip().decode('utf-8', 'replace')
    return line.split()[0] if line else None


def same_install(rass_path: str, executable: str) -> bool:
    """Does the rass script at RASS_PATH run in EXECUTABLE's env?  The
    script's #! interpreter, or the script itself, sits in the same bin
    dir as EXECUTABLE (dirs compared resolved, the interpreter not: a
    venv's python is a symlink to the base one)."""
    want = os.path.realpath(os.path.dirname(executable))
    candidates = [os.path.dirname(os.path.realpath(rass_path))]
    if interp := _interpreter_of(rass_path):
        candidates.append(os.path.dirname(interp))
    return any(os.path.realpath(c) == want for c in candidates)


def check_rass_on_path(report: Report) -> None:
    """Record `which rass` on the effective PATH; RASS_EXECUTABLE_MISMATCH
    (info) when it is missing or another install (§7)."""
    found = shutil.which('rass')
    report.which_rass = found
    if found is None:
        report.add(
            'info',
            'RASS_EXECUTABLE_MISMATCH',
            None,
            'no rass on the effective PATH: an editor started with this '
            'env cannot launch rass by name',
        )
    elif not same_install(found, sys.executable):
        report.add(
            'info',
            'RASS_EXECUTABLE_MISMATCH',
            None,
            f'the rass on PATH ({found}) is not this install '
            f'({sys.executable}); an editor runs that one',
        )


def _new_record(index: int, spec: ServerSpec) -> dict[str, Any]:
    return {
        'index': index,
        'label': spec.label,
        'cmd': list(spec.cmd),
        'resolved': None,
        'interpreter': None,
        'status': 'not-started',
        'init_ms': None,
        'returncode': None,
        'server_info': None,
        'capabilities': None,
        'config_sections': [],
        'log': [],
        'diagnostics': {'publishes': 0, 'items': 0, 'first_ms': None},
        'shutdown_ms': None,
        'stderr_tail': [],
    }


async def run(report: Report, commands: list[list[str]]) -> int:
    """Fill REPORT.  Return the signal number if one stopped check."""
    opts = report.opts
    # The file is chosen by the environment check runs in, before
    # --env-from-systemd replaces it (RASS_CONFIG and --no-config stay
    # in the caller's hands); its PATH goes on the new base (§3, §5)
    config_error = None
    try:
        config = load_global_config(opts.no_config)
    except GlobalConfigError as e:
        config_error = e
        config = GlobalConfig(e.path, e.source)
    if opts.env_from_systemd:
        try:
            systemd_env = read_systemd_env()
        except OSError as e:
            print(f'rass check: error: {e}', file=sys.stderr)
            report.exit_code = 2
            return 0
        os.environ.clear()
        os.environ.update(systemd_env)
    if opts.path is not None:
        os.environ['PATH'] = opts.path  # before the preset import (§2)
    path_before_config = _path_dirs()
    report.env = {
        'source': 'systemd' if opts.env_from_systemd else 'inherit',
        'path_override': opts.path is not None,
        'config': {'path': config.path, 'source': config.source},
        'path_before_config': path_before_config,
        'path_added_by_config': {'prepend': [], 'append': []},
        'path_before_preset': path_before_config,
        'path_added_by_preset': [],
        'path_removed_by_preset': [],
    }
    if config_error is not None:
        report.add(
            'error',
            'GLOBAL_CONFIG_ERROR',
            None,
            str(config_error),
            'fix the file, or pass --no-config',
        )
        report.exit_code = 2
        return 0
    if config.ignored:
        report.add('warn', 'GLOBAL_CONFIG_IGNORED', None, config.ignored)
    report.env['path_added_by_config'] = apply_global_config(config)
    path_before = _path_dirs()
    report.env['path_before_preset'] = path_before
    entries: list = []
    origins: list[str] = []
    if opts.preset is not None:
        try:
            path = _find_preset(opts.preset)
        except SpecError as e:
            report.add('error', 'PRESET_NOT_FOUND', None, str(e))
            report.exit_code = 2
            return 0
        try:
            preset = load_preset(path)
        except SpecError as e:
            report.add('error', 'PRESET_IMPORT_ERROR', None, str(e))
            return 0
        except Exception as e:  # noqa: BLE001 (the preset's own code)
            report.add(
                'error',
                'PRESET_IMPORT_ERROR',
                None,
                f'preset {path} failed to load:\n{_traceback_tail(e)}',
            )
            return 0
        path_after = _path_dirs()
        report.env['path_added_by_preset'] = [
            d for d in path_after if d not in path_before
        ]
        report.env['path_removed_by_preset'] = [
            d for d in path_before if d not in path_after
        ]
        base = preset.logic_class or LspLogic
        report.preset = {
            'name': opts.preset,
            'path': preset.path,
            'logic_class': base.__name__,
        }
        entries = list(preset.servers)
        preset_routes = getattr(preset, 'routes', None)
        routes_source = preset.routes_source
        origins = server_origins(preset)
    else:
        base = LspLogic
        preset_routes = None
        routes_source = ''
    if routes_section_wanted(preset_routes, getattr(opts, 'route', None)):
        report.routes = []  # filled once initialize has answered
    if opts.logic_class is not None:
        try:
            base = resolve_logic_class(opts.logic_class)
        except SpecError as e:
            print(f'rass check: error: {e}', file=sys.stderr)
            report.exit_code = 2
            return 0
        report.preset['logic_class'] = base.__name__
    entries += commands
    origins += [f'CLI server {i}' for i in range(len(commands))]
    if not entries:
        print('rass check: error: no servers', file=sys.stderr)
        report.exit_code = 2
        return 0
    try:
        specs = normalize_servers(entries, origins=origins)
    except SpecError as e:
        report.add('error', 'PRESET_IMPORT_ERROR', None, str(e))
        return 0
    try:
        routes, warns = build_routes(
            preset_routes,
            opts.route,
            source=routes_source,
            labels=[s.label for s in specs],
            logic_class=base,
        )
    except SpecError as e:
        if not preset_routes and opts.route:  # only --route is wrong
            print(f'rass check: error: {e}', file=sys.stderr)
            report.exit_code = 2
            return 0
        report.add('error', 'PRESET_IMPORT_ERROR', None, str(e))
        return 0
    for w in warns:
        print(f'rass check: warning: {w}', file=sys.stderr)
    # --root is the children's cwd unless the spec has its own (§1)
    specs = [s if s.cwd else replace(s, cwd=opts.root) for s in specs]
    report.servers = [_new_record(i, s) for i, s in enumerate(specs)]
    passed = [
        s for s, rec in zip(specs, report.servers) if preflight(report, s, rec)
    ]
    if not passed or passed[0] is not specs[0]:
        # No promotion (§3): logic classes bind servers by position
        return 0
    session = Session(report, passed, base, routes)
    return await session.run()


SYSTEMCTL_TIMEOUT_S = 10.0

# After check's initialize timer, how long to wait for rass's merged
# reply when the primary has answered
INIT_REPLY_GRACE_S = 1.0


def read_systemd_env() -> dict[str, str]:
    """The user manager's env, from `systemctl --user show-environment`.
    Raise OSError if systemctl is missing, fails or hangs."""
    cmd = ['systemctl', '--user', 'show-environment']
    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors='surrogateescape',
            timeout=SYSTEMCTL_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise OSError(f'--env-from-systemd: {" ".join(cmd)}: {e}') from e
    if p.returncode != 0:
        why = p.stderr.strip() or f'exit {p.returncode}'
        raise OSError(f'--env-from-systemd: {" ".join(cmd)}: {why}')
    return parse_show_environment(p.stdout)


# One-letter escapes in a $'...' value (bash ANSI-C quoting)
_C_ESCAPES = {
    'a': 7, 'b': 8, 'e': 27, 'E': 27, 'f': 12, 'n': 10, 'r': 13,
    't': 9, 'v': 11, '\\': 92, "'": 39, '"': 34, '?': 63,
}  # fmt: skip


def _unescape_ansi_c(body: str) -> str:
    """Undo the $'...' quoting that systemd uses for unusual values.
    Octal and hex escapes are bytes, decoded as UTF-8 at the end."""
    out = bytearray()
    i, n = 0, len(body)
    while i < n:
        c = body[i]
        i += 1
        if c != '\\' or i == n:
            out += c.encode('utf-8', 'surrogateescape')
            continue
        c = body[i]
        i += 1
        if c in _C_ESCAPES:
            out.append(_C_ESCAPES[c])
        elif c in '01234567':
            j = i - 1
            while i < n and i - j < 3 and body[i] in '01234567':
                i += 1
            out.append(int(body[j:i], 8) & 0xFF)
        elif c == 'x':
            j = i
            while i < n and i - j < 2 and body[i] in string.hexdigits:
                i += 1
            out += bytes([int(body[j:i], 16)]) if i > j else b'\\x'
        elif c in 'uU':
            j = i
            width = 4 if c == 'u' else 8
            while i < n and i - j < width and body[i] in string.hexdigits:
                i += 1
            if i > j:
                out += chr(int(body[j:i], 16)).encode('utf-8')
            else:
                out += b'\\' + c.encode()
        else:
            out += b'\\' + c.encode('utf-8', 'surrogateescape')
    return out.decode('utf-8', 'surrogateescape')


def parse_show_environment(text: str) -> dict[str, str]:
    """Parse `systemctl show-environment` output: KEY=VALUE lines, where
    a VALUE may be $'...' quoted.  Lines without '=' are ignored."""
    env: dict[str, str] = {}
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if not sep or not key:
            continue
        if len(value) >= 3 and value.startswith("$'") and value.endswith("'"):
            value = _unescape_ansi_c(value[2:-1])
        env[key] = value
    return env


# Log messages kept per server in JSON, and quoted per finding
LOG_MAX = 200
LOG_QUOTED = 3


def _cut(line: str, n: int = 160) -> str:
    return line if len(line) <= n else line[: n - 1] + '…'


def _read_head(path: str, n: int) -> bytes:
    with open(path, 'rb') as f:
        return f.read(n)


def _hover_chars(payload: Any) -> int:
    """The length of a hover's text: MarkupContent, MarkedString or a
    list of MarkedStrings."""
    contents = payload.get('contents') if isinstance(payload, dict) else None
    items = contents if isinstance(contents, list) else [contents]
    total = 0
    for item in items:
        if isinstance(item, str):
            total += len(item)
        elif isinstance(item, dict) and isinstance(item.get('value'), str):
            total += len(item['value'])
    return total


def _path_dirs() -> list[str]:
    return [d for d in os.environ.get('PATH', '').split(os.pathsep) if d]


# Lines of a preset's traceback in its PRESET_IMPORT_ERROR (§2)
TRACEBACK_LINES = 10


def _traceback_tail(e: BaseException) -> str:
    """The last lines of E's traceback, without rass's and importlib's
    own frames: what the preset's author needs."""
    tb = traceback.TracebackException.from_exception(e)
    pkg = os.path.dirname(os.path.abspath(__file__))
    tb.stack = traceback.StackSummary.from_list(
        [
            f
            for f in tb.stack
            if not f.filename.startswith(('<frozen', pkg + os.sep))
        ]
    )
    lines = ''.join(tb.format()).rstrip('\n').splitlines()
    return '\n'.join(lines[-TRACEBACK_LINES:])


# Where servers are often installed but not always on PATH (§3)
WELL_KNOWN_DIRS = (
    '~/.local/share/nvim/mason/bin',
    '~/.local/bin',
    '~/.npm-global/bin',
    '~/.cargo/bin',
    '~/go/bin',
)

PREFLIGHT_STATUS = {
    'not-found': ('missing', 'SERVER_BINARY_MISSING'),
    'not-executable': ('not-executable', 'SERVER_NOT_EXECUTABLE'),
}


def preflight(report: Report, spec: ServerSpec, rec: dict[str, Any]) -> bool:
    """Check SPEC can launch, without starting it (§3).  On failure,
    record a finding and mark REC; an optional server's is a warning."""
    try:
        rec['resolved'] = check_launchable(spec)
    except ServerLaunchError as e:
        status, code = PREFLIGHT_STATUS.get(
            e.reason, ('launch-error', 'LAUNCH_ERROR')
        )
        rec['status'] = status
        message, hint = e.reason_text, None
        if e.reason == 'not-found':
            dirs = (e.path or '').split(os.pathsep)
            message = f"'{e.cmd[0]}' not found on PATH: {', '.join(dirs)}"
            hint = _off_path_hint(e.cmd[0], dirs)
        level = 'warn' if spec.optional else 'error'
        report.add(level, code, spec.label, message, hint)
        return False
    if sys.platform == 'win32':
        return True  # no shebangs (§3)
    try:
        with open(rec['resolved'], 'rb') as f:
            shebang = parse_shebang(f.read(SHEBANG_BYTES))
    except OSError:
        return True  # the launch reports it
    if shebang is None:
        return True
    name, via_env = shebang
    if via_env:
        env = effective_env(spec)
        search = (os.environ if env is None else env).get('PATH', os.defpath)
        found = shutil.which(name, path=search)
        where = f'on PATH: {search.replace(os.pathsep, ", ")}'
    else:
        found = (
            name if os.path.isfile(name) and os.access(name, os.X_OK) else None
        )
        where = 'or is not executable'
    rec['interpreter'] = {'name': name, 'resolved': found}
    if found is not None:
        return True
    rec['status'] = 'interp-missing'
    report.add(
        'warn' if spec.optional else 'error',
        'INTERPRETER_MISSING',
        spec.label,
        f"{rec['resolved']} needs interpreter '{name}', not found {where}",
    )
    return False


# A shebang line is read from at most this many bytes (§3)
SHEBANG_BYTES = 256


# languageId by extension (§5.4); anything else is plaintext
LANGUAGE_IDS = {
    'py': 'python', 'pyi': 'python', 'ts': 'typescript',
    'tsx': 'typescriptreact', 'js': 'javascript', 'jsx': 'javascriptreact',
    'vue': 'vue', 'css': 'css', 'scss': 'scss', 'less': 'less',
    'html': 'html', 'json': 'json', 'md': 'markdown', 'rs': 'rust',
    'go': 'go', 'lua': 'lua', 'sh': 'shellscript', 'toml': 'toml',
    'yaml': 'yaml', 'yml': 'yaml', 'c': 'c', 'cpp': 'cpp', 'nix': 'nix',
}  # fmt: skip


def language_id(path: str) -> str:
    ext = os.path.splitext(path)[1].lstrip('.').lower()
    return LANGUAGE_IDS.get(ext, 'plaintext')


# Kate's servers.LANG keys, where they differ from the languageId
KATE_SETTINGS_KEYS = {
    'shellscript': 'bash',
    'typescriptreact': 'typescript',
    'javascriptreact': 'javascript',
}


def load_settings(
    path: str, key: str | None, files: list[str]
) -> tuple[Any, str]:
    """The settings object in PATH, and where it came from.  PATH is
    Kate's lspclient/settings.json (use servers.KEY.settings; KEY
    defaults from the first of FILES) or a plain object.  Raise
    UsageError (exit 2).  Messages never quote values."""
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except OSError as e:
        raise UsageError(f'{path}: {e.strerror or e}') from None
    except (ValueError, UnicodeDecodeError) as e:
        where = (
            f'line {e.lineno}' if isinstance(e, json.JSONDecodeError) else ''
        )
        raise UsageError(f'{path}: not JSON {where}'.rstrip()) from None
    if not isinstance(data, dict):
        raise UsageError(f'{path}: want a JSON object')
    servers = data.get('servers')
    if not isinstance(servers, dict) or (
        key is None and not all(isinstance(v, dict) for v in servers.values())
    ):
        if key is not None:
            raise UsageError(f'{path}: no servers object for --settings-key')
        return data, path  # a plain object
    if key is None:
        if not files:
            raise UsageError(
                f"{path}: Kate format: give --settings-key LANG or a FILE "
                f"(it has: {', '.join(sorted(servers)) or 'nothing'})"
            )
        lang = language_id(files[0])
        key = KATE_SETTINGS_KEYS.get(lang, lang)
    block = servers.get(key)
    if not isinstance(block, dict):
        raise UsageError(
            f"{path}: no servers.{key} "
            f"(it has: {', '.join(sorted(servers)) or 'nothing'})"
        )
    return block.get('settings'), f'{path} [servers.{key}.settings]'


def config_section(settings: Any, section: Any) -> Any:
    """Kate's answer for one workspace/configuration item: the whole
    object for no section or '', else walk the dotted path; null for a
    missing key or no settings (§4)."""
    if settings is None or not section:
        return settings
    node = settings
    for part in str(section).split('.'):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def answer_kind(value: Any) -> tuple[str, int]:
    """(answer_kind, answer_keys) for a configuration answer."""
    if value is None:
        return 'null', 0
    if isinstance(value, dict):
        return 'object', len(value)
    if isinstance(value, list):
        return 'array', len(value)
    return 'scalar', 0


# A FILE over this size is not opened (FILE_SKIPPED)
FILE_MAX_BYTES = 1 << 20


def file_skip_reason(data: bytes) -> str | None:
    """Why a FILE with contents DATA gets no didOpen, or None."""
    if len(data) > FILE_MAX_BYTES:
        return 'over 1 MiB'
    try:
        data.decode('utf-8')
    except UnicodeDecodeError:
        return 'not UTF-8'
    return None


_IDENT = re.compile(r'[^\W\d]\w*')
_COMMENT_STARTS = ('#', '//', '/*', '--', ';')
_IMPORT = re.compile(
    r'(import|from|use|using|package|require|@import|@use)\b'
    r'|(const|let|var)\b.*\brequire\('
)
# Leading words to step over, so the hover lands on a name
_KEYWORDS = frozenset({
    'def', 'class', 'async', 'function', 'fn', 'pub', 'export', 'default',
    'const', 'let', 'var', 'static', 'public', 'private', 'protected', 'local',
    'type', 'interface', 'struct', 'enum', 'impl', 'mod', 'func', 'val',
    'final', 'abstract',
})  # fmt: skip


def hover_position(text: str) -> tuple[int, int] | None:
    """The hover sample's 1-based (line, column) in TEXT (§5.4): the
    first identifier, skipping blank, comment and import lines, block
    comments and Python docstrings, and leading keywords.  The column
    counts code points."""
    closer = None  # the end of the block comment or docstring we are in
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        if closer is not None:
            if closer in s:
                closer = None
            continue
        for opener, close in (('/*', '*/'), ('"""', '"""'), ("'''", "'''")):
            if s.startswith(opener):
                if close not in s[len(opener) :]:
                    closer = close
                break
        else:
            if not s or s.startswith(_COMMENT_STARTS) or _IMPORT.match(s):
                continue
            for m in _IDENT.finditer(line):
                if m.group() not in _KEYWORDS:
                    return n, m.start() + 1
    return None


def parse_shebang(head: bytes) -> tuple[str, bool] | None:
    """The interpreter of a file starting with HEAD: (NAME, True) for
    '#!/usr/bin/env [-S] [VAR=val ...] NAME [args]', where NAME is
    searched on PATH, (PATH, False) for an absolute interpreter.  None
    if there is no shebang (ELF and Mach-O binaries have none)."""
    head = head[:SHEBANG_BYTES]
    if not head.startswith(b'#!'):
        return None
    line = head[2:].split(b'\n', 1)[0]
    # split() also drops a CRLF file's trailing CR
    words = line.decode('utf-8', errors='replace').split()
    if not words:
        return None
    if os.path.basename(words[0]) != 'env':
        return words[0], False
    rest = iter(words[1:])
    for word in rest:
        if word in ('-u', '--unset'):
            next(rest, None)  # takes an argument
        elif word.startswith('-') or '=' in word:
            continue  # -S, -i, VAR=val
        else:
            return word, True
    return None


def _off_path_hint(name: str, path_dirs: list[str]) -> str | None:
    on_path = {os.path.realpath(d) for d in path_dirs if d}
    for d in WELL_KNOWN_DIRS:
        full = os.path.expanduser(d)
        if os.path.realpath(full) in on_path:
            continue
        exe = os.path.join(full, name)
        if os.path.isfile(exe) and os.access(exe, os.X_OK):
            return f'{exe} exists, but {d} is not on PATH'
    return None


def capability_summary(caps: Any) -> dict[str, Any] | None:
    """Truthy provider keys, trigger characters, the executeCommand
    count and the position encoding of an initialize result (§5.2)."""
    if not isinstance(caps, dict):
        return None
    triggers = {}
    for key in ('completionProvider', 'signatureHelpProvider'):
        opts = caps.get(key)
        if isinstance(opts, dict) and opts.get('triggerCharacters'):
            triggers[key] = list(opts['triggerCharacters'])
    cmds = caps.get('executeCommandProvider')
    return {
        'providers': sorted(
            k
            for k, v in caps.items()
            if k.endswith('Provider') and supported(v)
        ),
        'trigger_characters': triggers,
        'execute_commands': len(cmds.get('commands') or [])
        if isinstance(cmds, dict)
        else 0,
        'position_encoding': caps.get('positionEncoding'),
    }


def _ms(t0: float) -> int:
    return round((time.monotonic() - t0) * 1000)


@dataclass
class HoverSample:
    """The hover in flight: when it was sent, the servers the logic
    targeted, and each one's (ms, payload, is_error)."""

    sent: float
    targets: list[str] | None = None
    replies: dict[str, tuple[int, Any, bool]] = field(default_factory=dict)


class Recorder:
    """What the recording logic saw, per server label (§5.1)."""

    def __init__(self, report: Report) -> None:
        self.report = report
        self.by_label = {s['label']: s for s in report.servers}
        self.init_sent: float | None = None
        self.init_seen: set[str] = set()
        self.hover: HoverSample | None = None
        self.opened: float | None = None  # the first didOpen
        # label -> type (1, 2) -> messages; label -> uri -> items
        self.levels: dict[str, dict[int, list[str]]] = {}
        self.diags: dict[str, dict[str, int]] = {}
        # label -> (when, null sections) of the last null answer;
        # label -> the error message logged after it
        self.null_answer: dict[str, tuple[float, list[Any]]] = {}
        self.null_then_error: dict[str, tuple[list[Any], str]] = {}
        self.logic: LspLogic | None = None  # the live logic instance

    def apply_edit(self, label: str, params: Any) -> None:
        """A server asked for an edit; check refuses it (§4)."""
        edit = params.get('edit') if isinstance(params, dict) else None
        uris: set[str] = set()
        if isinstance(edit, dict):
            if isinstance(changes := edit.get('changes'), dict):
                uris.update(map(str, changes))
            for c in edit.get('documentChanges') or []:
                if isinstance(c, dict):
                    doc = c.get('textDocument')
                    uri = doc.get('uri') if isinstance(doc, dict) else None
                    uri = uri or c.get('uri') or c.get('newUri')
                    if uri:
                        uris.add(str(uri))
        title = params.get('label') if isinstance(params, dict) else None
        what = f' "{_cut(str(title))}"' if title else ''
        n = len(uris)
        self.report.add(
            'warn',
            'APPLY_EDIT_REFUSED',
            label,
            f"workspace/applyEdit{what} for {n} file{'s' if n != 1 else ''} "
            'refused: rass check is read-only',
        )

    def configuration(self, label: str, params: Any, answers: Any) -> None:
        """Record the sections a server asked and the kind of each
        answer, after rass's overlay; never the values (§4)."""
        rec = self.by_label.get(label)
        if rec is None or not isinstance(answers, list):
            return
        items = params.get('items') if isinstance(params, dict) else None
        nulls = []
        for i, value in enumerate(answers):
            item = (
                items[i] if isinstance(items, list) and i < len(items) else None
            )
            section = item.get('section') if isinstance(item, dict) else None
            kind, keys = answer_kind(value)
            rec['config_sections'].append(
                {'section': section, 'answer_kind': kind, 'answer_keys': keys}
            )
            if kind == 'null':
                nulls.append(section)
        if nulls:
            self.null_answer[label] = (time.monotonic(), nulls)

    def notification(self, label: str, method: str, params: Any) -> None:
        """Record a server's logMessage/showMessage and
        publishDiagnostics (§5.1)."""
        rec = self.by_label.get(label)
        if rec is None or not isinstance(params, dict):
            return
        if method in ('window/logMessage', 'window/showMessage'):
            kind, msg = params.get('type'), params.get('message')
            if not isinstance(msg, str):
                msg = repr(msg)
            if len(rec['log']) < LOG_MAX:
                rec['log'].append({'type': kind, 'message': msg})
            if kind in (1, 2):
                self.levels.setdefault(label, {}).setdefault(kind, []).append(
                    msg
                )
            null = self.null_answer.get(label)
            if (
                kind == 1
                and method == 'window/logMessage'
                and null is not None
                and label not in self.null_then_error
                and time.monotonic() - null[0]
                <= self.report.opts.settle_ms / 1000
            ):
                self.null_then_error[label] = (null[1], msg)
        elif method == 'textDocument/publishDiagnostics':
            d = rec['diagnostics']
            d['publishes'] += 1
            if d['first_ms'] is None:
                d['first_ms'] = _ms(
                    self.opened or self.init_sent or time.monotonic()
                )
            items = params.get('diagnostics')
            by_uri = self.diags.setdefault(label, {})
            by_uri[str(params.get('uri'))] = (
                len(items) if isinstance(items, list) else 0
            )
            d['items'] = sum(by_uri.values())

    def log_findings(self) -> None:
        """SERVER_LOG_ERROR (warn) and SERVER_LOG_WARN (info), one per
        server and level, quoting the first few messages (§5.2); and
        CONFIG_ANSWERED_NULL (§4)."""
        for label, (sections, msg) in self.null_then_error.items():
            names = ', '.join(
                repr(s) if s else 'the whole configuration' for s in sections
            )
            self.report.add(
                'warn',
                'CONFIG_ANSWERED_NULL',
                label,
                f'workspace/configuration got null for {names}, then the '
                f'server logged an error: {_cut(msg)}',
                hint='pass --settings with the settings your editor sends',
            )
        for label, levels in self.levels.items():
            for kind, code, level, word in (
                (1, 'SERVER_LOG_ERROR', 'warn', 'error'),
                (2, 'SERVER_LOG_WARN', 'info', 'warning'),
            ):
                if msgs := levels.get(kind):
                    shown = [_cut(m) for m in msgs[:LOG_QUOTED]]
                    if len(msgs) > LOG_QUOTED:
                        shown.append(f'(and {len(msgs) - LOG_QUOTED} more)')
                    n = len(msgs)
                    head = f"{n} {word} message{'s' if n > 1 else ''} logged:"
                    self.report.add(
                        level, code, label, '\n'.join([head, *shown])
                    )

    def response(
        self, label: str, method: str | None, payload: Any, is_error: bool
    ) -> None:
        if method == 'textDocument/hover' and self.hover is not None:
            self.hover.replies[label] = (
                _ms(self.hover.sent),
                payload,
                is_error,
            )
            return
        rec = self.by_label.get(label)
        if rec is None or method != 'initialize' or rec['status'] == 'timeout':
            return  # (a reply after check's timer stays a timeout)
        self.init_seen.add(label)
        if self.init_sent is not None:
            rec['init_ms'] = _ms(self.init_sent)
        if is_error:
            rec['status'] = 'init-error'
            msg = payload.get('message') if isinstance(payload, dict) else None
            self.report.add(
                'error',
                'INIT_ERROR',
                label,
                f'initialize failed: {msg or repr(payload)}',
            )
            return
        rec['status'] = 'ok'
        if isinstance(payload, dict):
            rec['server_info'] = payload.get('serverInfo')
            rec['capabilities'] = capability_summary(
                payload.get('capabilities')
            )
        if rec['server_info'] is None:
            self.report.add(
                'info', 'NO_SERVER_INFO', label, 'initialize gave no serverInfo'
            )


def make_recording_logic(base: type[LspLogic], rec: Recorder) -> type[LspLogic]:
    class RecordingLogic(base):  # observe only; SPEC-check-command §5
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            rec.logic = self

        async def on_server_notification(self, method, params, source):
            rec.notification(source.label, method, params)  # read-only
            return await super().on_server_notification(method, params, source)

        async def on_server_request(self, method, params, source):
            if method == 'workspace/applyEdit':
                rec.apply_edit(source.label, params)
            return await super().on_server_request(method, params, source)

        async def on_client_request(self, method, params, servers):
            out = await super().on_client_request(method, params, servers)
            if method == 'textDocument/hover' and rec.hover is not None:
                targets = out if isinstance(out, list) else []
                rec.hover.targets = [s.label for s in targets]
            return out

        async def on_client_response(
            self, method, request_params, response_payload, is_error, server
        ):
            await super().on_client_response(
                method, request_params, response_payload, is_error, server
            )
            if method == 'workspace/configuration' and not is_error:
                # After super(): the rass overlay has applied (§4)
                rec.configuration(
                    server.label, request_params, response_payload
                )

        async def on_server_response(
            self, method, request_params, payload, is_error, server
        ):
            # Before super(): pristine
            rec.response(server.label, method, deepcopy(payload), is_error)
            return await super().on_server_response(
                method, request_params, payload, is_error, server
            )

    RecordingLogic.__name__ = base.__name__
    RecordingLogic.__qualname__ = f'Recording[{base.__qualname__}]'
    return RecordingLogic


# Kate 26.08.3's shutdown: id-less, no reply awaited, exit at once
# (lspclientserver.cpp:1723-1737)
KATE_SHUTDOWN = (
    {'jsonrpc': '2.0', 'method': 'shutdown'},
    {'jsonrpc': '2.0', 'method': 'exit'},
)

KATE_TOKEN_TYPES = (
    'namespace', 'type', 'class', 'enum', 'interface', 'struct',
    'typeParameter', 'parameter', 'variable', 'property', 'enumMember',
    'event', 'function', 'method', 'macro', 'keyword', 'modifier',
    'comment', 'string', 'number', 'regexp', 'operator',
)  # fmt: skip


def kate_capabilities() -> dict[str, Any]:
    """Kate 26.08.3's initialize capabilities, without workspace
    folders and with snippets off: its defaults
    (lspclientserver.cpp:1780-1850)."""
    return {
        'textDocument': {
            'documentSymbol': {'hierarchicalDocumentSymbolSupport': True},
            'publishDiagnostics': {'relatedInformation': True},
            'codeAction': {
                'codeActionLiteralSupport': {
                    'codeActionKind': {
                        'valueSet': ['quickfix', 'refactor', 'source']
                    }
                }
            },
            'semanticTokens': {
                'requests': {'range': True, 'full': {'delta': True}},
                'tokenTypes': list(KATE_TOKEN_TYPES),
                'tokenModifiers': [],
                'formats': ['relative'],
            },
            'synchronization': {'didSave': True},
            'selectionRange': {'dynamicRegistration': False},
            'hover': {'contentFormat': ['markdown', 'plaintext']},
            'completion': {
                'completionItem': {
                    'snippetSupport': False,
                    'resolveSupport': {
                        'properties': ['additionalTextEdits', 'documentation']
                    },
                }
            },
            'inlayHint': {'dynamicRegistration': False},
        },
        'window': {
            'workDoneProgress': True,
            'showMessage': {
                'messageActionItem': {'additionalPropertiesSupport': True}
            },
        },
        'workspace': {'configuration': True},
    }


class _PipeWriter:
    """A StreamWriter look-alike that feeds a StreamReader."""

    def __init__(self, sink: asyncio.StreamReader) -> None:
        self.sink = sink
        self.closed = False

    def write(self, data: bytes) -> None:
        if not self.closed:
            self.sink.feed_data(data)

    async def drain(self) -> None:
        await asyncio.sleep(0)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.sink.feed_eof()

    def is_closing(self) -> bool:
        return self.closed

    async def wait_closed(self) -> None:
        return None


class SessionEnded(Exception):
    """rass ended (or a signal came) while check waited for a reply."""


class Session:
    """One live session: the real run_multiplexer and a fake client."""

    def __init__(
        self,
        report: Report,
        specs: list[ServerSpec],
        base: type[LspLogic],
        routes: Routes = NO_ROUTES,
    ) -> None:
        self.report = report
        self.routes = routes
        self.opts = report.opts
        self.specs = specs
        self.rec = Recorder(report)
        self.logic_class = make_recording_logic(base, self.rec)
        self.procs: list[InferiorProcess] = []
        self.to_rass = asyncio.StreamReader()
        self.from_rass = asyncio.StreamReader()
        self.client = _PipeWriter(self.to_rass)
        self.pending: dict[int, asyncio.Future] = {}
        self.next_id = 0
        self.stop = asyncio.Event()
        self.signums: list[int] = []
        self.rass_task: asyncio.Task | None = None
        self.initialized = False
        self.gave_up = False  # check stopped rass itself

    # -- the fake client --------------------------------------------

    def send(self, msg: dict[str, Any]) -> None:
        self.client.write(encode_message({'jsonrpc': '2.0', **msg}))

    async def request(
        self,
        method: str,
        params: Any,
        timeout: float | None = None,
        on_timeout: Callable[[], float] | None = None,
    ) -> dict[str, Any] | None:
        """Send a request; its reply, or None on TIMEOUT.  Raise
        SessionEnded if rass ends or a signal comes first.  ON_TIMEOUT,
        if given, runs when TIMEOUT expires and returns how many more
        seconds to wait."""
        self.next_id += 1
        req_id = self.next_id
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self.pending[req_id] = fut
        msg: dict[str, Any] = {'id': req_id, 'method': method}
        if params is not None:
            msg['params'] = params
        self.send(msg)
        try:
            reply = await self.wait_for(fut, timeout)
            if reply is None and on_timeout and (extra := on_timeout()):
                reply = await self.wait_for(fut, extra)
            return reply
        finally:
            self.pending.pop(req_id, None)

    async def wait_for(self, fut: asyncio.Future, timeout: float | None) -> Any:
        assert self.rass_task is not None
        stopped = asyncio.ensure_future(self.stop.wait())
        try:
            await asyncio.wait(
                [fut, self.rass_task, stopped],
                timeout=timeout,
                return_when=asyncio.FIRST_COMPLETED,
            )
        finally:
            stopped.cancel()
        if fut.done():
            return fut.result()
        if self.rass_task.done() or self.stop.is_set():
            raise SessionEnded
        return None

    def answer(self, msg: dict[str, Any]) -> None:
        """Answer a server->client request locally (§4)."""
        method = msg['method']
        kate = self.opts.client == 'kate'
        result: Any = None
        error: dict[str, Any] | None = None
        if method == 'workspace/configuration':
            items = (msg.get('params') or {}).get('items') or []
            settings = self.opts.settings_obj
            result = [
                config_section(
                    settings,
                    item.get('section') if isinstance(item, dict) else None,
                )
                for item in items
            ]
        elif method in (
            'window/workDoneProgress/create',
            'client/registerCapability',
        ) or (
            method == 'workspace/semanticTokens/refresh'
            if kate
            else method == 'client/unregisterCapability'
            or method.endswith('/refresh')
        ):
            result = None
        elif method == 'workspace/applyEdit':
            result = {
                'applied': False,
                'failureReason': 'rass check is read-only',
            }
        elif method == 'window/showDocument':
            result = {'success': False}
        elif method == 'window/showMessageRequest':
            result = {} if kate else None
        elif method == 'workspace/workspaceFolders':
            result = None if kate else [self.folder()]
        else:
            error = {'code': -32601, 'message': f'{method} not supported'}
        reply: dict[str, Any] = {'id': msg['id']}
        if error is not None:
            reply['error'] = error
        else:
            reply['result'] = result
        self.send(reply)

    async def read_loop(self) -> None:
        while True:
            try:
                msg = await read_message(self.from_rass)
            except ValueError:
                continue
            if msg is None:
                return
            if 'method' not in msg:
                fut = self.pending.get(msg.get('id'))  # type: ignore[arg-type]
                if fut is not None and not fut.done():
                    fut.set_result(msg)
            elif 'id' in msg:
                self.answer(msg)

    def folder(self) -> dict[str, str]:
        root = self.opts.root
        return {'uri': Path(root).as_uri(), 'name': os.path.basename(root)}

    def initialize_params(self) -> dict[str, Any]:
        root = self.opts.root
        if self.opts.client == 'kate':
            return {
                'rootPath': root,
                'rootUri': Path(root).as_uri(),
                'capabilities': kate_capabilities(),
                'initializationOptions': None,
                'processId': os.getpid(),
            }
        caps: dict[str, Any] = {
            'workspace': {
                'configuration': True,
                'workspaceFolders': True,
                'applyEdit': True,
                'didChangeConfiguration': {'dynamicRegistration': False},
            },
            'textDocument': {
                'synchronization': {'didSave': True},
                'hover': {'contentFormat': ['markdown', 'plaintext']},
                'publishDiagnostics': {'relatedInformation': True},
            },
            'window': {
                'workDoneProgress': True,
                'showDocument': {'support': True},
            },
        }
        params: dict[str, Any] = {
            'processId': os.getpid(),
            'rootUri': Path(root).as_uri(),
            'rootPath': root,
            'capabilities': caps,
        }
        params['clientInfo'] = {'name': 'rass-check', 'version': __version__}
        params['workspaceFolders'] = [self.folder()]
        caps['general'] = {'positionEncodings': ['utf-16']}
        return params

    # -- the session --------------------------------------------------

    def rass_opts(self) -> argparse.Namespace:
        args = ['--initialize-timeout-ms', str(self.opts.timeout_ms)]
        if self.opts.drop_tardy:
            args.append('--drop-tardy')
        if self.opts.stream_diagnostics:
            args.append('--stream-diagnostics')
        out = main_parser().parse_args(args)
        out.routes = self.routes  # built and validated in run()
        return out

    def on_signal(self, signum: int) -> None:
        if not self.stop.is_set():
            self.signums.append(signum)
            self.stop.set()

    async def run(self) -> int:
        loop = asyncio.get_running_loop()
        if os.name == 'posix':
            for sig in (signal.SIGTERM, signal.SIGINT):
                loop.add_signal_handler(sig, self.on_signal, sig)
        reader = asyncio.ensure_future(self.read_loop())
        self.rass_task = asyncio.ensure_future(
            run_multiplexer(
                self.specs,
                self.logic_class,
                opts=self.rass_opts(),
                client_reader=self.to_rass,
                client_writer=cast(
                    asyncio.StreamWriter, _PipeWriter(self.from_rass)
                ),
                on_launch=self.procs.append,
                stop=self.stop,
            )
        )
        try:
            try:
                await self.flow()
            except SessionEnded:
                pass
            await self.finish()
        finally:
            self.rec.log_findings()
            await self.cleanup()
            reader.cancel()
            for p in self.procs:
                self.rec.by_label[p.name]['returncode'] = p.process.returncode
            if os.name == 'posix':
                for sig in (signal.SIGTERM, signal.SIGINT):
                    loop.remove_signal_handler(sig)
        return self.signums[0] if self.signums else 0

    async def flow(self) -> None:
        self.rec.init_sent = time.monotonic()
        reply = await self.request(
            'initialize',
            self.initialize_params(),
            self.opts.timeout_ms / 1000,
            on_timeout=self.init_timer_fired,
        )
        self.mark_init_timeouts()
        if reply is None or 'result' not in reply:
            # Nothing to shut down gracefully: clean up at once (§6)
            self.gave_up = True
            self.stop.set()
            return
        self.send({'method': 'initialized', 'params': {}})
        self.initialized = True
        if self.report.routes is not None and self.rec.logic is not None:
            self.report.routes = route_rows(self.rec.logic, self.routes)
        if self.opts.settings is not None:
            self.send(
                {
                    'method': 'workspace/didChangeConfiguration',
                    'params': {'settings': self.opts.settings_obj},
                }
            )
        for path in self.opts.files:
            await self.sample_file(path)
        await self.shutdown()

    def init_timer_fired(self) -> float:
        """check's own initialize timer fired (S1).  Mark the servers
        that have not answered.  If the primary has, rass's merged reply
        is due (its --initialize-timeout-ms is the same timer): wait a
        little longer for it.  Otherwise give up now."""
        self.mark_init_timeouts()
        primary = self.report.servers[0]['label']
        return INIT_REPLY_GRACE_S if primary in self.rec.init_seen else 0

    def mark_init_timeouts(self) -> None:
        for rec in self.report.servers:
            label = rec['label']
            if (
                rec['status'] == 'not-started'
                and self.launched(label)
                and label not in self.rec.init_seen
            ):
                rec['status'] = 'timeout'
                self.report.add(
                    'error',
                    'INIT_TIMEOUT',
                    label,
                    f'no initialize reply in {self.opts.timeout_ms} ms',
                )

    async def sleep(self, seconds: float) -> None:
        """Sleep; raise SessionEnded if rass ends or a signal comes."""
        never = asyncio.get_running_loop().create_future()
        try:
            await self.wait_for(never, seconds)
        finally:
            never.cancel()

    async def sample_file(self, path: str) -> None:
        """didOpen PATH, settle, one hover, didClose (§2 step 6, §5.4)."""
        entry: dict[str, Any] = {
            'path': path,
            'language_id': language_id(path),
            'position': None,
            'hover': [],
        }
        self.report.files.append(entry)
        data = b''
        try:
            data = _read_head(path, FILE_MAX_BYTES + 1)
        except OSError as e:
            reason: str | None = f'cannot read: {e.strerror or e}'
        else:
            reason = file_skip_reason(data)
        if reason is not None:
            self.report.add('warn', 'FILE_SKIPPED', None, f'{path}: {reason}')
            return
        text = data.decode('utf-8')
        if self.rec.opened is None:
            self.rec.opened = time.monotonic()
        doc = {'uri': Path(os.path.abspath(path)).as_uri()}
        self.send(
            {
                'method': 'textDocument/didOpen',
                'params': {
                    'textDocument': {
                        **doc,
                        'languageId': entry['language_id'],
                        'version': 1,
                        'text': text,
                    }
                },
            }
        )
        settle = self.opts.settle_ms / 1000
        await self.sleep(settle)
        pos = self.opts.position or hover_position(text)
        if pos is not None:
            entry['position'] = list(pos)
            entry['hover'] = await self.hover(path, doc, text, pos, settle)
        self.send(
            {'method': 'textDocument/didClose', 'params': {'textDocument': doc}}
        )

    async def hover(
        self,
        path: str,
        doc: dict[str, str],
        text: str,
        pos: tuple[int, int],
        settle: float,
    ) -> list[dict[str, Any]]:
        """One hover at POS; per live server, what came of it."""
        line, col = pos
        lines = text.splitlines()
        before = lines[line - 1][: col - 1] if line <= len(lines) else ''
        position = {
            'line': line - 1,
            'character': len(before.encode('utf-16-le')) // 2,
        }
        sample = self.rec.hover = HoverSample(time.monotonic())
        try:
            await self.request(
                'textDocument/hover',
                {'textDocument': doc, 'position': position},
                settle,
            )
        finally:
            self.rec.hover = None
        out = []
        for rec in self.report.servers:
            label = rec['label']
            if rec['status'] != 'ok':
                continue
            h: dict[str, Any] = {
                'server': label,
                'ms': None,
                'kind': 'not-routed',
                'chars': None,
            }
            if label in (sample.targets or []):
                h['kind'] = 'timeout'
            if reply := sample.replies.get(label):
                h['ms'], payload, is_error = reply
                if is_error:
                    h['kind'] = 'error'
                    msg = (
                        payload.get('message')
                        if isinstance(payload, dict)
                        else None
                    )
                    self.report.add(
                        'error',
                        'REQUEST_ERROR',
                        label,
                        f'hover in {path}: {msg or repr(payload)}',
                    )
                elif payload is None:
                    h['kind'] = 'null'
                else:
                    h['kind'] = 'result'
                    h['chars'] = _hover_chars(payload)
            elif h['kind'] == 'timeout':
                self.report.add(
                    'warn',
                    'REQUEST_TIMEOUT',
                    label,
                    f'no hover reply in {self.opts.settle_ms} ms for {path}',
                )
            out.append(h)
        return out

    def launched(self, label: str) -> InferiorProcess | None:
        return next((p for p in self.procs if p.name == label), None)

    async def shutdown(self) -> None:
        """The profile's shutdown and exit (§4)."""
        if self.opts.client == 'kate':
            for msg in KATE_SHUTDOWN:
                self.client.write(encode_message(msg))
            return
        await self.request('shutdown', None, SHUTDOWN_REPLY_TIMEOUT_S)
        self.send({'method': 'exit'})

    async def finish(self) -> None:
        """Wait for rass to end; record crashes and shutdown times."""
        assert self.rass_task is not None
        if not self.stop.is_set():
            await asyncio.wait(
                [self.rass_task], timeout=EXIT_GRACE_S + TERM_GRACE_S
            )
        exc = None
        if self.rass_task.done() and not self.rass_task.cancelled():
            exc = self.rass_task.exception()
        if isinstance(exc, ServerCrashed):
            await self.crashed(exc.label, exc.returncode)
        elif isinstance(exc, LaunchFailed):
            for e in exc.errors:
                self.launch_error(e)
        elif exc is not None:
            raise exc
        for p in self.procs:
            rec = self.rec.by_label[p.name]
            if rec['status'] == 'ok' and not self.gave_up and self.died(p):
                # A death rass took for part of the shutdown
                await self.crashed(p.name, p.process.returncode)
            elif rec['status'] == 'not-started' and self.died_early(p):
                # Died before answering initialize: not merely cut short
                await self.crashed(p.name, p.process.returncode)
            if p.server.shutdown_ms is not None:
                rec['shutdown_ms'] = round(p.server.shutdown_ms)
            rec['stderr_tail'] = p.ring.tail(STDERR_TAIL_JSON)

    @staticmethod
    def died(p: InferiorProcess) -> bool:
        """Did P die on its own before check's backstop?  An error
        exit, or a signal before it answered shutdown.  (A signal after
        the reply is rass's reaper ending a slow exit.)"""
        rc = p.process.returncode
        if rc is None or rc == 0:
            return False
        return rc > 0 or p.server.shutdown_ms is None

    @staticmethod
    def died_early(p: InferiorProcess) -> bool:
        """Did P, which never answered initialize, exit on its own?
        Only an error exit counts: a signal is rass's teardown after
        another server's crash."""
        rc = p.process.returncode
        return rc is not None and rc > 0

    async def crashed(self, label: str, returncode: int | None) -> None:
        rec = self.rec.by_label[label]
        proc = self.launched(label)
        if proc is not None:
            if returncode is None:
                await _wait_proc(proc, DEATH_GRACE_S)
                returncode = proc.process.returncode
            if proc.stderr_task is not None and not proc.stderr_task.done():
                await asyncio.wait([proc.stderr_task], timeout=1.0)
        rec['status'] = 'crashed'
        rec['returncode'] = returncode
        self.report.add(
            'error',
            'SERVER_CRASHED',
            label,
            f'server exited during the session (returncode {returncode})',
        )

    def launch_error(self, e: ServerLaunchError) -> None:
        rec = self.rec.by_label.get(e.label)
        if rec is not None:
            rec['status'] = 'launch-error'
        self.report.add('error', 'LAUNCH_ERROR', e.label, e.reason_text)

    async def cleanup(self) -> None:
        """Steps (2)-(3) of §6.  If rass still runs, set stop: its
        signal schedule sends 'exit', then SIGTERM and SIGKILL to the
        groups (not cancel(), which would leave its tasks unreaped).
        Then kill what is left of the groups ourselves, and reap."""
        assert self.rass_task is not None
        if not self.rass_task.done():
            self.stop.set()
            await asyncio.wait(
                [self.rass_task], timeout=2 * SIGNAL_GRACE_S + TERM_GRACE_S
            )
        await kill_groups(self.procs)
        for p in self.procs:
            await _wait_proc(p, TERM_GRACE_S)
        if not self.rass_task.done():
            self.rass_task.cancel()
        await asyncio.gather(self.rass_task, return_exceptions=True)


async def _wait_proc(p: InferiorProcess, timeout: float) -> None:
    if p.process.returncode is None:
        await asyncio.wait(
            [asyncio.ensure_future(p.process.wait())], timeout=timeout
        )
