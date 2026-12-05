#!/usr/bin/env python
"""Server for silent-targets: advertises hover, definition and rename.
Run with --silent, it answers only initialize and shutdown."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    opts=args,
    capabilities={
        'hoverProvider': True,
        'definitionProvider': True,
        'referencesProvider': True,
        'renameProvider': True,
    },
    request_handlers={
        'textDocument/hover': lambda _id, _p: None,
        'textDocument/definition': lambda _id, _p: [],
        'textDocument/rename': lambda _id, _p: None,
    },
)
