#!/usr/bin/env python
"""Toy for crash-stash-dropped: completion items carrying
data {"origin": "<name>-secret"}, and completionItem/resolve.
Harness flags from toy_options."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    capabilities={
        'textDocumentSync': {'openClose': True, 'change': 1},
        'completionProvider': {'resolveProvider': True},
    },
    request_handlers={
        'textDocument/completion': lambda i, p: [
            {
                'label': f'{args.name} item',
                'data': {'origin': f'{args.name}-secret'},
            }
        ],
        'completionItem/resolve': lambda i, p: {**p, 'detail': args.name},
    },
    opts=args,
)
