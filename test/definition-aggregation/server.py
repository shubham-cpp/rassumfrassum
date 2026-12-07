#!/usr/bin/env python3
"""
Server that provides definitionProvider capability.
"""

import random

from test2 import run_toy_server, toy_args

args = toy_args(
    has_definition={
        'action': 'store_true',
        'help': 'Whether this server provides definitions',
    },
    in_dict={
        'action': 'store_true',
        'help': 'Whether the definition location provided is contained in a dictionary',
    },
    as_link={
        'action': 'store_true',
        'help': 'Whether the definition location returned provided is a link',
    },
    const={
        'action': 'store_true',
        'help': 'Whether the definition location returned contains always the same range',
    },
)

capabilities = {}
if args.has_definition:
    capabilities['definitionProvider'] = True


def handle_find_definition(msg_id, params):
    startLine, startChar = 0, 0
    endLine, endChar = 0, 10
    if not args.const:
        startLine, startChar = (
            random.randint(11, 10000),
            random.randint(0, 1000),
        )
        endLine, endChar = startLine, startChar + random.randint(1, 1000)

    definition = {
        'uri': 'file:///const.py' if args.const else f'file:///{args.name}.py',
        'range': {
            'start': {'line': startLine, 'character': startChar},
            'end': {'line': endLine, 'character': endChar},
        },
    }

    if args.as_link:
        definition = {
            'targetUri': definition['uri'],
            'targetSelectionRange': definition['range'],
            'targetRange': definition['range'],
        }

    return definition if args.in_dict else [definition]


run_toy_server(
    name=args.name,
    capabilities=capabilities,
    request_handlers={'textDocument/definition': handle_find_definition},
)
