#!/usr/bin/env python
"""Server for class-fanout-admits: records the hovers it receives."""

from test2 import run_toy_server, toy_args

args = toy_args()

seen: list[str] = []


def hover(msg_id, params):
    seen.append(params['textDocument']['uri'].rsplit('/', 1)[-1])
    return {'contents': f'{args.name} hover'}


def xseen(msg_id, params):
    return seen


run_toy_server(
    name=args.name,
    request_handlers={'textDocument/hover': hover, 'x/seen': xseen},
)
