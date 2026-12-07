#!/usr/bin/env python
"""
rassumfrassum - A simple LSP multiplexer that forwards JSONRPC messages.
"""

import argparse
import asyncio
import os
import signal
import sys
from collections.abc import Callable

from . import __version__
from .frassum import LspLogic
from .globalconfig import apply_global_config, load_global_config
from .logsetup import protect_stdout
from .preset import load_preset, resolve_logic_class, server_origins
from .rassum import run_multiplexer
from .routing import build_routes
from .serverspec import (
    LaunchFailed,
    MultiplexerError,
    SpecError,
    normalize_servers,
)
from .stdio import create_stdin_reader, create_stdout_writer
from .util import (
    LOG_DEBUG,
    LOG_EVENT,
    LOG_INFO,
    LOG_SILENT,
    LOG_TRACE,
    LOG_WARN,
    fatal,
    log,
    open_log_file,
    set_log_level,
    set_max_log_length,
    warn,
)


def parse_server_commands(argv: list[str]) -> tuple[list[str], list[list[str]]]:
    """
    Split argv on '--' separators.
    Returns (rass_args, [server_command1, server_command2, ...])
    """
    if "--" not in argv:
        return argv, []

    # Find all '--' separator indices
    separator_indices = [i for i, arg in enumerate(argv) if arg == "--"]

    # Everything before first '--' is rass options
    rass_args = argv[: separator_indices[0]]

    # Split server commands
    server_commands: list[list[str]] = []
    for i, sep_idx in enumerate(separator_indices):
        # Find start and end of this server command
        start = sep_idx + 1
        end = (
            separator_indices[i + 1]
            if i + 1 < len(separator_indices)
            else len(argv)
        )

        server_cmd: list[str] = argv[start:end]
        if server_cmd:  # Only add non-empty commands
            server_commands.append(server_cmd)

    return rass_args, server_commands


def _int_from(low: int, what: str) -> Callable[[str], int]:
    """An argparse type: an int >= LOW, else `must be WHAT, got N`."""

    def parse(s: str) -> int:
        n = int(s)  # ValueError: argparse's usual "invalid int value"
        if n < low:
            raise argparse.ArgumentTypeError(f'must be {what}, got {n}')
        return n

    parse.__name__ = 'int'
    return parse


async def _serve_stdio(specs, logic_class, opts, proto=None) -> int:
    """Run the multiplexer on the process's stdin and stdout.

    On POSIX, SIGTERM and SIGINT set the multiplexer's stop event
    (SPEC-core-protocol §2.5); the first one decides the exit code,
    128 + signum, and a second one is ignored."""
    stop = asyncio.Event()
    signums: list[int] = []

    def on_signal(signum: int) -> None:
        if stop.is_set():
            return
        log(f"{signal.Signals(signum).name} received, exiting")
        signums.append(signum)
        stop.set()

    if os.name == 'posix':
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, on_signal, sig)
    rc = await run_multiplexer(
        specs,
        logic_class,
        opts=opts,
        client_reader=await create_stdin_reader(),
        client_writer=await create_stdout_writer(proto),
        stop=stop,
    )
    return 128 + signums[0] if signums else rc


def build_parser() -> argparse.ArgumentParser:
    """The parser for rass options (everything before the first '--')."""
    parser = argparse.ArgumentParser(
        prog='rass',
        usage="%(prog)s [-h] [%(prog)s options] [preset] [-- server1 [args...] [-- server2 ...]]",
        add_help=True,
    )

    parser.add_argument(
        '--version', action='version', version=f'%(prog)s {__version__}'
    )
    parser.add_argument(
        'preset', nargs='?', help='Preset name or path to preset file'
    )
    parser.add_argument(
        '--server-stderr',
        choices=['log', 'discard', 'inherit'],
        default='log',
        help="Servers' stderr: log it as '[label] line', discard it, or "
        'inherit it, so it reaches the editor raw (default: log).',
    )
    parser.add_argument(
        '--quiet-server',
        action='store_true',
        help='Same as --server-stderr=discard.',
    )
    parser.add_argument(
        '--delay-ms',
        type=_int_from(0, 'non-negative'),
        default=0,
        metavar='N',
        help='Delay all messages from rass by N ms.',
    )
    parser.add_argument(
        '--initialize-timeout-ms',
        type=int,
        default=20000,
        metavar='N',
        help='Wait N ms for all servers to answer initialize (default: 20000).',
    )
    parser.add_argument(
        '--request-timeout-ms',
        type=_int_from(1, 'positive'),
        default=30000,
        metavar='N',
        help='Answer a forwarded request N ms after it was sent if its '
        'servers have not: with what arrived, else null (an error for '
        'requests that change things) (default: 30000).',
    )
    parser.add_argument(
        '--drop-tardy',
        action='store_true',
        help='Drop tardy messages instead of re-sending aggregations.',
    )
    parser.add_argument(
        '--stream-diagnostics',
        action=argparse.BooleanOptionalAction,
        default=False,
        help='Stream diagnostics as they arrive (default: disabled).',
    )
    parser.add_argument(
        '--no-diagnostic-filters',
        action='store_true',
        help="Pass every server diagnostic through: skip servers' "
        'diagnostics.ignore rules and the diagnostic_filter hook.',
    )
    parser.add_argument(
        '--route',
        action='append',
        default=[],
        metavar='FAMILY=TARGET',
        help='Route a feature family (format, rename, hover, ...) or an '
        'extension method to TARGET: a server label, comma-separated '
        'labels, or primary, first, all, none.  Repeatable; wins over '
        "the preset's routes.",
    )
    parser.add_argument(
        '--logic-class',
        type=str,
        default=None,
        metavar='CLASS',
        help='Logic class to use for routing (default: LspLogic).',
    )
    parser.add_argument(
        '--no-config',
        action='store_true',
        help='Read no global rass.toml (env: RASS_CONFIG=FILE reads FILE '
        'instead, RASS_CONFIG= none).',
    )
    parser.add_argument(
        '--log-level',
        type=str,
        choices=['silent', 'warn', 'info', 'event', 'debug', 'trace'],
        default='event',
        help='Set logging verbosity (default: event).',
    )
    parser.add_argument(
        '--log-file',
        metavar='PATH',
        default=None,
        help='Append the log to PATH, at event level or --log-level if more '
        'verbose (env: RASS_LOG_FILE; the flag wins).',
    )
    parser.add_argument(
        '--max-log-length',
        type=int,
        default=4000,
        metavar='N',
        help='Maximum log message length in characters; 0 for unlimited (default: 4000).',
    )
    return parser


def main(argv=None) -> None:
    """
    Parse arguments and start the multiplexer.
    """
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == 'check':
        # Before any other parsing; a preset named check stays
        # reachable as ./check.py (SPEC-check-command §1)
        from . import check

        sys.exit(check.main(argv[1:]))

    # Parse multiple '--' separators for multiple servers
    rass_args, server_commands = parse_server_commands(argv)

    parser = build_parser()
    opts = parser.parse_args(rass_args)
    opts.language_aliases = {}  # doc-filters; a preset may set them

    # After parse_args (--help and --version print to stdout), before
    # anything opens a file (which could take a closed fd 1) or loads a
    # preset (whose print() must not reach the protocol)
    try:
        proto = protect_stdout()
    except OSError:
        fatal("stdout is closed; no protocol channel")
        sys.exit(1)

    # Set log level based on argument
    log_level_map = {
        'silent': LOG_SILENT,
        'warn': LOG_WARN,
        'info': LOG_INFO,
        'event': LOG_EVENT,
        'debug': LOG_DEBUG,
        'trace': LOG_TRACE,
    }
    set_log_level(log_level_map[opts.log_level])
    set_max_log_length(opts.max_log_length)
    log_file = opts.log_file or os.environ.get('RASS_LOG_FILE')
    if log_file:
        open_log_file(log_file)

    # The global rass.toml: its PATH goes in before any preset's (§3)
    try:
        global_config = load_global_config(opts.no_config)
    except SpecError as e:
        fatal(f"config error: {e}")
        sys.exit(2)
    apply_global_config(global_config)

    # Load preset if specified
    preset_logic_class = None
    preset_routes = None
    routes_source = ''
    entries: list = []
    origins: list[str] = []
    if opts.preset:
        try:
            preset = load_preset(opts.preset)
        except SpecError as e:
            fatal(f"config error: {e}")
            sys.exit(2)
        preset_logic_class = preset.logic_class
        preset_routes, routes_source = preset.routes, preset.routes_source
        opts.language_aliases = preset.language_aliases
        entries = list(preset.servers)
        origins = server_origins(preset)
    entries += server_commands
    origins += [f"CLI server {i}" for i in range(len(server_commands))]

    # Choice order: --logic-class, then the preset's class, then LspLogic
    try:
        if opts.logic_class is not None:
            logic_class = resolve_logic_class(opts.logic_class)
        else:
            logic_class = preset_logic_class or LspLogic
    except SpecError as e:
        fatal(f"config error: {e}")
        sys.exit(2)

    if not entries:
        fatal(
            "no servers given; usage: rass [OPTIONS] -- <server> [args] "
            "[-- <server> [args]]..."
        )
        sys.exit(1)

    try:
        specs = normalize_servers(entries, origins=origins)
        # After the logic class is final, before any launch (§9)
        opts.routes, warns = build_routes(
            preset_routes,
            opts.route,
            source=routes_source,
            labels=[s.label for s in specs],
            logic_class=logic_class,
        )
    except SpecError as e:
        fatal(f"config error: {e}")
        sys.exit(2)
    for w in warns:
        warn(w)

    # The only place that prints the fatal line or picks the exit code
    try:
        rc = asyncio.run(_serve_stdio(specs, logic_class, opts, proto))
    except KeyboardInterrupt:
        log("\nShutting down...")
        return
    except LaunchFailed as e:
        for err in e.errors:
            fatal(str(err))
        sys.exit(1)
    except MultiplexerError as e:  # ServerCrashed
        fatal(str(e))
        sys.exit(1)
    except Exception as e:  # noqa: BLE001 (last resort: report, exit 1)
        fatal(f"{type(e).__name__}: {e}")
        sys.exit(1)
    sys.exit(rc)


if __name__ == "__main__":
    main()
