#!/usr/bin/env python
"""Toy server for crash-report-at-warn: with --panic, print a fake Rust
panic and exit 101 when 'initialized' arrives."""

import argparse
import os
import sys

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--panic', action='store_true')
args = parser.parse_args()


def handle_initialized(_params) -> None:
    if args.panic:
        print(
            "thread 'main' panicked at FAKE-PANIC", file=sys.stderr, flush=True
        )
        os._exit(101)


run_toy_server(
    name=args.name, notification_handlers={'initialized': handle_initialized}
)
