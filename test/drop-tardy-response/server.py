#!/usr/bin/env python
"""Server for drop-tardy-response: the toy server whose hover reply
names it, after --hover-delay MS."""

import asyncio

from test2 import run_toy_server, toy_args

args = toy_args(hover_delay={'type': int, 'default': 0, 'metavar': 'MS'})


async def hover(_id, _params):
    await asyncio.sleep(args.hover_delay / 1000)
    return {'contents': {'kind': 'markdown', 'value': f'from {args.name}'}}


run_toy_server(
    name=args.name, opts=args, request_handlers={'textDocument/hover': hover}
)
