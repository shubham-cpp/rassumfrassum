#!/usr/bin/env python
"""Server for harness-yoyo: crashes after initialized if asked."""

import os

from test2 import log, run_toy_server, toy_args

args = toy_args(crash_after_init=True)


def handle_initialized(params):
    if args.crash_after_init:
        log(args.name, 'Crashing as requested')
        os._exit(42)


run_toy_server(
    name=args.name, notification_handlers={'initialized': handle_initialized}
)
