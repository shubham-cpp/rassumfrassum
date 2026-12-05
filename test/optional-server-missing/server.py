#!/usr/bin/env python
"""Toy server for optional-server-missing: hover answers its name."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', required=True)
args = parser.parse_args()
run_toy_server(
    name=args.name,
    request_handlers={
        'textDocument/hover': lambda msg_id, params: {'contents': args.name}
    },
    opts=args,
)
