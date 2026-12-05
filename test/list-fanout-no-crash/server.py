#!/usr/bin/env python
"""Server for list-fanout-no-crash: list results and errors."""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()
first = args.name == 's1'

ERROR = {'code': -32001, 'message': 'boom', 'data': {'k': [1, None]}}


async def folding(msg_id, params):
    # s1 answers last: the merge goes by rank, not arrival
    if first:
        await asyncio.sleep(0.2)
    line = 0 if first else 2
    return [{'startLine': line, 'endLine': line + 1}]


async def xlist(msg_id, params):
    if first:
        await asyncio.sleep(0.2)
    return [1, {'a': 1}] if first else [{'a': 1}, 2]


def error_reply(msg_id, params, send):
    send({'jsonrpc': '2.0', 'id': msg_id, 'error': ERROR})


run_toy_server(
    name=args.name,
    capabilities={'foldingRangeProvider': True},
    request_handlers={
        'textDocument/foldingRange': folding,
        'x/list': xlist,
    },
    raw_request_handlers={'x/err': error_reply, 'x/allerr': error_reply},
)
