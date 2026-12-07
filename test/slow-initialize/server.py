#!/usr/bin/env python
"""
Server that can delay its initialize response (toy --initialize-delay)
and provide definitions.
"""

from test2 import run_toy_server, toy_args

args = toy_args(
    definition={
        'action': 'store_true',
        'help': 'Advertise and answer textDocument/definition',
    },
)


def handle_initialize(msg_id, params):
    capabilities = {'textDocumentSync': 2}
    if args.definition:
        capabilities['definitionProvider'] = True
    return {
        'capabilities': capabilities,
        'serverInfo': {'name': args.name, 'version': '1.0.0'},
    }


def handle_definition(msg_id, params):
    return [
        {
            'uri': f"file:///tmp/{args.name}.py",
            'range': {
                'start': {'line': 0, 'character': 0},
                'end': {'line': 0, 'character': 1},
            },
        }
    ]


run_toy_server(
    name=args.name,
    request_handlers={
        'initialize': handle_initialize,
        'textDocument/definition': handle_definition,
    },
    opts=args,
)
