#!/usr/bin/env python
"""Server for empty-list-replies: --colors advertises colorProvider
and answers with nothing."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--colors', action='store_true')
args = parser.parse_args()

run_toy_server(
    name=args.name,
    capabilities={'colorProvider': True} if args.colors else {},
    request_handlers={
        'textDocument/documentColor': lambda i, p: None,
        'textDocument/colorPresentation': lambda i, p: None,
    },
)
