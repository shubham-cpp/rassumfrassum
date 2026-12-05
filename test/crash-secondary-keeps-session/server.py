#!/usr/bin/env python
"""Toy server for crash-* scenarios: hover (toy default) and a code
action naming the server; harness flags from toy_options."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    capabilities={
        'textDocumentSync': {'openClose': True, 'change': 1, 'save': True},
        'codeActionProvider': True,
    },
    request_handlers={
        'textDocument/codeAction': lambda i, p: [{'title': f'{args.name} fix'}],
    },
    opts=args,
)
