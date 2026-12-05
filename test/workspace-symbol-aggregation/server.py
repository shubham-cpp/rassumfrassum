#!/usr/bin/env python
"""Server for workspace-symbol-aggregation: s1 answers late; both
know f, each has a WorkspaceSymbol of its own."""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--delay', type=float, default=0)
args = parser.parse_args()
NAME = args.name
RANGE = {
    'start': {'line': 1, 'character': 0},
    'end': {'line': 1, 'character': 1},
}
F = {
    'name': 'f',
    'kind': 12,
    'location': {'uri': 'file:///tmp/a.py', 'range': RANGE},
}
OWN = {
    's1': {'name': 'g', 'kind': 5, 'location': {'uri': 'file:///tmp/g.py'}},
    's2': {
        'name': 'h',
        'kind': 5,
        'location': {'uri': 'file:///tmp/h.py'},
        'data': {'id': 'h'},
    },
}


async def symbols(msg_id, params):
    await asyncio.sleep(args.delay)
    return [dict(F), OWN[NAME]]


def resolve(msg_id, params):
    return {
        **params,
        'location': {**params['location'], 'range': RANGE},
        'containerName': f'{NAME} got {params.get("data")!r}',
    }


run_toy_server(
    name=NAME,
    capabilities={'workspaceSymbolProvider': {'resolveProvider': True}},
    request_handlers={
        'workspace/symbol': symbols,
        'workspaceSymbol/resolve': resolve,
    },
)
