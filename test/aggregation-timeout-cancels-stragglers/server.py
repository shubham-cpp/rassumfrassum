#!/usr/bin/env python
"""Server for aggregation-timeout-cancels-stragglers: definition
answers one location, or never with --never-answer."""

import asyncio

from test2 import run_toy_server, toy_args

args = toy_args('s1', never_answer=True)


async def definition(_id, params):
    if args.never_answer:
        await asyncio.Event().wait()
    return [
        {
            'uri': params['textDocument']['uri'],
            'range': {
                'start': {'line': 1, 'character': 0},
                'end': {'line': 1, 'character': 3},
            },
        }
    ]


run_toy_server(
    name=args.name,
    opts=args,
    capabilities={'definitionProvider': True},
    request_handlers={'textDocument/definition': definition},
)
