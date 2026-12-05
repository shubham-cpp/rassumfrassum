#!/usr/bin/env python
"""Toy server whose hover names it."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    request_handlers={
        'textDocument/hover': lambda msg_id, params: {
            'contents': {'kind': 'markdown', 'value': f'from {args.name}'}
        }
    },
    opts=args,
)
