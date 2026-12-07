#!/usr/bin/env python
"""Toy server for optional-server-missing: hover answers its name."""

from test2 import run_toy_server, toy_args

args = toy_args()
run_toy_server(
    name=args.name,
    request_handlers={
        'textDocument/hover': lambda msg_id, params: {'contents': args.name}
    },
    opts=args,
)
