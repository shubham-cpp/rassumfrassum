#!/usr/bin/env python
"""Server for aggregation-timeout-cancels-stragglers: definition
answers one location, or never with --never-answer."""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument('--never-answer', action='store_true')
toy_options(parser)
args = parser.parse_args()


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
