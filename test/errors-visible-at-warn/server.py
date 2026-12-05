#!/usr/bin/env python
"""Server for errors-visible-at-warn test: crashes after initialized if asked."""

import argparse
import os

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--crash-after-init', action='store_true')
args = parser.parse_args()


def handle_initialized(params):
    if args.crash_after_init:
        os._exit(42)


run_toy_server(
    name=args.name, notification_handlers={'initialized': handle_initialized}
)
