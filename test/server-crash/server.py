#!/usr/bin/env python
"""Server for server-crash test"""

import sys

from test2 import log, run_toy_server, toy_args

args = toy_args(
    crash_after_init=True,
    truncate={
        'action': 'store_true',
        'help': 'before crashing, write a frame cut short in its body',
    },
)


def handle_initialized(params):
    if args.crash_after_init:
        log(args.name, "Crashing as requested")
        if args.truncate:
            sys.stdout.buffer.write(b'Content-Length: 100\r\n\r\n{"jsonrpc"')
            sys.stdout.buffer.flush()
        sys.exit(42)


run_toy_server(
    name=args.name, notification_handlers={'initialized': handle_initialized}
)
