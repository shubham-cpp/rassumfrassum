#!/usr/bin/env python
"""Toy server whose hover names it."""

from test2 import run_toy_server, toy_args

args = toy_args('s1')

run_toy_server(
    name=args.name,
    request_handlers={
        'textDocument/hover': lambda msg_id, params: {
            'contents': {'kind': 'markdown', 'value': f'from {args.name}'}
        }
    },
    opts=args,
)
