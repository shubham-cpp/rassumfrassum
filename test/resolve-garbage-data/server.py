#!/usr/bin/env python
"""Server for resolve-garbage-data test."""

from test2 import run_toy_server, toy_args

args = toy_args()


def handle_resolve(msg_id, params):
    return {**(params or {}), 'detail': f'resolved by {args.name}'}


run_toy_server(
    name=args.name,
    capabilities={'completionProvider': {'resolveProvider': True}},
    request_handlers={'completionItem/resolve': handle_resolve},
)
