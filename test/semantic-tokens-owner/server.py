#!/usr/bin/env python
"""Server for semantic-tokens-owner: its legend and results name it."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', required=True)
parser.add_argument('--tokens', action='store_true')
args = parser.parse_args()
NAME = args.name

caps: dict = {'textDocumentSync': {'openClose': True, 'change': 1}}
if args.tokens:
    caps['semanticTokensProvider'] = {
        'legend': {'tokenTypes': [NAME], 'tokenModifiers': []},
        'full': {'delta': True},
        'range': True,
    }

run_toy_server(
    name=NAME,
    capabilities=caps,
    request_handlers={
        'textDocument/semanticTokens/full': lambda i, p: {
            'resultId': NAME,
            'data': [],
        },
        'textDocument/semanticTokens/full/delta': lambda i, p: {
            'resultId': NAME,
            'edits': [],
        },
        'textDocument/semanticTokens/range': lambda i, p: {
            'resultId': NAME,
            'data': [],
        },
    },
    opts=args,
)
