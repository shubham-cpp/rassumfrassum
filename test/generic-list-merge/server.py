#!/usr/bin/env python
"""Server for generic-list-merge test: one workspace symbol each."""

from test2 import run_toy_server, toy_args

args = toy_args(symbol={'required': True})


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
