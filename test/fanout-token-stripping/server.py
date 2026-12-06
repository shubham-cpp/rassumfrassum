#!/usr/bin/env python
"""Server for fanout-token-stripping: hover and rename answer
trivially; --record keeps the params each one got."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()


def hover(_id, _params):
    return {'contents': {'kind': 'plaintext', 'value': args.name}}


def rename(_id, _params):
    return {'changes': {}}


run_toy_server(
    name=args.name,
    opts=args,
    capabilities={'hoverProvider': True, 'renameProvider': True},
    request_handlers={
        'textDocument/hover': hover,
        'textDocument/rename': rename,
    },
)
