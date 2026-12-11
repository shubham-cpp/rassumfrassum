#!/usr/bin/env python
"""rassumfrassum - A simple LSP multiplexer that forwards JSONRPC messages."""

import argparse
import asyncio
import os
import signal
import sys
from collections.abc import Callable

from .cli import ServerSetup, add_option, parse_server_commands
from .globalconfig import apply_global_config, load_global_config
from .logsetup import protect_stdout
from .preset import load_preset
from .rassum import run_multiplexer
from .serverspec import LaunchFailed, MultiplexerError, SpecError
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

LOG_LEVELS = {
    'silent': LOG_SILENT,
    'warn': LOG_WARN,
    'info': LOG_INFO,
    'event': LOG_EVENT,
    'debug': LOG_DEBUG,
    'trace': LOG_TRACE,
}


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


class _VersionAction(argparse._VersionAction):
    """argparse's version action, reading `__version__` (importlib.metadata,
    ~30 ms) only when --version is given, not on every start."""

    def __call__(self, parser, namespace, values, option_string=None):
        from . import __version__

        self.version = f'%(prog)s {__version__}'
        super().__call__(parser, namespace, values, option_string)


def build_parser() -> argparse.ArgumentParser:
    """The parser for rass options (everything before the first '--')."""
    parser = argparse.ArgumentParser(
        prog='rass',
        usage="%(prog)s [-h] [%(prog)s options] [preset] [-- server1 [args...] [-- server2 ...]]",
        add_help=True,
    )

    parser.add_argument('--version', action=_VersionAction)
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
    add_option(parser, '--drop-tardy')
    add_option(parser, '--stream-diagnostics')
    parser.add_argument(
        '--no-diagnostic-filters',
        action='store_true',
        help="Pass every server diagnostic through: skip servers' "
        'diagnostics.ignore rules and the diagnostic_filter hook.',
    )
    parser.add_argument(
        '--home-spelled-root',
        action='store_true',
        help="Respell an initialize root under realpath($HOME) under "
        "$HOME when $HOME is a symlink, for an editor (Kate) that "
        'resolves symlinks in the root but not in document URIs.',
    )
    add_option(parser, '--route')
    add_option(parser, '--logic-class')
    add_option(parser, '--no-config')
    parser.add_argument(
        '--log-level',
        choices=list(LOG_LEVELS),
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
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == 'check':
        # Before any other parsing; a preset named check stays
        # reachable as ./check.py (SPEC-check-command §1)
        from . import check

        sys.exit(check.main(argv[1:]))

    rass_args, server_commands = parse_server_commands(argv)
    opts = build_parser().parse_args(rass_args)

    # After parse_args (--help and --version print to stdout), before
    # anything opens a file (which could take a closed fd 1) or loads a
    # preset (whose print() must not reach the protocol)
    try:
        proto = protect_stdout()
    except OSError:
        fatal("stdout is closed; no protocol channel")
        sys.exit(1)

    set_log_level(LOG_LEVELS[opts.log_level])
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

    try:
        preset = load_preset(opts.preset) if opts.preset else None
        setup = ServerSetup.of(preset, server_commands)
        opts.language_aliases = setup.language_aliases  # doc-filters
        logic_class = setup.choose_logic_class(opts.logic_class)
    except SpecError as e:
        fatal(f"config error: {e}")
        sys.exit(2)

    if not setup.entries:
        fatal(
            "no servers given; usage: rass [OPTIONS] -- <server> [args] "
            "[-- <server> [args]]..."
        )
        sys.exit(1)

    try:
        specs = setup.specs()
        opts.routes, warns = setup.build_routes(specs, opts.route, logic_class)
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
