#!/usr/bin/env python
"""Server for generic-list-merge test: one workspace symbol each."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--symbol', required=True)
args = parser.parse_args()


def handle_symbol(msg_id, params):
    return [
        {
            'name': args.symbol,
            'kind': 12,
            'location': {
                'uri': f'file:///tmp/{args.symbol}.py',
                'range': {
                    'start': {'line': 0, 'character': 0},
                    'end': {'line': 0, 'character': 1},
                },
            },
        }
    ]


run_toy_server(
    name=args.name,
    capabilities={'workspaceSymbolProvider': True},
    request_handlers={'workspace/symbol': handle_symbol},
)
