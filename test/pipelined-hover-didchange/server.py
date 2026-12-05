#!/usr/bin/env python
"""Server for pipelined-hover-didchange: hover answers with the number
of didChange seen for the hovered URI; definition answers []."""

import argparse
import asyncio
from collections import Counter

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument('--definition-delay-ms', type=int, default=0)
toy_options(parser)
args = parser.parse_args()
changes: Counter[str] = Counter()


def on_change(params):
    changes[params['textDocument']['uri']] += 1


def hover(_id, params):
    n = changes[params['textDocument']['uri']]
    return {'contents': {'kind': 'plaintext', 'value': str(n)}}


async def definition(_id, params):
    await asyncio.sleep(args.definition_delay_ms / 1000)
    return []


run_toy_server(
    name=args.name,
    opts=args,
    capabilities={'definitionProvider': True, 'textDocumentSync': 1},
    request_handlers={
        'textDocument/hover': hover,
        'textDocument/definition': definition,
    },
    notification_handlers={'textDocument/didChange': on_change},
)
