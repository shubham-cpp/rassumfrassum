#!/usr/bin/env python
"""Server for cancel-replies-once: answers definition after --delay MS."""

import argparse
import asyncio

from rassumfrassum.test2 import log, run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument(
    '--delay',
    metavar='MS',
    type=int,
    default=0,
    help='answer textDocument/definition after MS ms',
)
toy_options(parser)
args = parser.parse_args()


async def handle_definition(msg_id, params):
    await asyncio.sleep(args.delay / 1000)
    log(args.name, f'answering definition {msg_id}')
    return [
        {
            'uri': f'file:///{args.name}.py',
            'range': {
                'start': {'line': 0, 'character': 0},
                'end': {'line': 0, 'character': 1},
            },
        }
    ]


run_toy_server(
    name=args.name,
    capabilities={'definitionProvider': True},
    request_handlers={'textDocument/definition': handle_definition},
    notification_handlers={'$/cancelRequest': lambda params: None},
    opts=args,
)
