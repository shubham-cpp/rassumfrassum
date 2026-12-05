#!/usr/bin/env python
"""Server for server-crash test"""

import argparse
import sys

from rassumfrassum.test2 import log, run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--crash-after-init', action='store_true')
parser.add_argument(
    '--truncate',
    action='store_true',
    help='before crashing, write a frame cut short in its body',
)
args = parser.parse_args()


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
