#!/usr/bin/env python
"""Server for drop-tardy-response: the toy server whose hover reply
names it, after --hover-delay MS."""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--hover-delay', type=int, default=0, metavar='MS')
toy_options(parser)
args = parser.parse_args()


async def hover(_id, _params):
    await asyncio.sleep(args.hover_delay / 1000)
    return {'contents': {'kind': 'markdown', 'value': f'from {args.name}'}}


run_toy_server(
    name=args.name, opts=args, request_handlers={'textDocument/hover': hover}
)
