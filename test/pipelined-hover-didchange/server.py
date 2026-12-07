#!/usr/bin/env python
"""Server for pipelined-hover-didchange and cancel-ordered: hover answers with the number
of didChange seen for the hovered URI; definition answers []."""

import asyncio
from collections import Counter

from test2 import run_toy_server, toy_args

args = toy_args('s1', definition_delay_ms=0)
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
