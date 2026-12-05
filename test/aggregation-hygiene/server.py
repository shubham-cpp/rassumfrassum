#!/usr/bin/env python
"""Server for aggregation-hygiene: hover's line picks the case.

line 0: both answer; 1: s2 answers late (timeout); 2: s1 says
'early', s2 late; 3: s1 says 'grace', s2 late; 4: both late (the
client cancels); 5: s1 says 'long', s2 late.  Completion: s1 has 2
items, s2 3, late on any line but 0."""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', required=True)
args = parser.parse_args()
NAME = args.name
WORDS = {0: NAME, 1: NAME, 2: 'early', 3: 'grace', 4: NAME, 5: 'long'}


async def hover(_id, params):
    line = params['position']['line']
    if line == 4 or (NAME == 's2' and line > 0):
        await asyncio.sleep(1.5)
    return {'contents': {'kind': 'plaintext', 'value': WORDS[line]}}


async def completion(_id, params):
    if NAME == 's2' and params['position']['line'] > 0:
        await asyncio.sleep(1.5)
    n = 2 if NAME == 's1' else 3
    return [{'label': f'{NAME}-{i}', 'data': i} for i in range(n)]


run_toy_server(
    name=NAME,
    capabilities={
        'hoverProvider': True,
        'completionProvider': {'resolveProvider': True},
        'textDocumentSync': {'openClose': True, 'change': 1},
    },
    request_handlers={
        'textDocument/hover': hover,
        'textDocument/completion': completion,
    },
    opts=args,
)
