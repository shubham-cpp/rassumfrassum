#!/usr/bin/env python
"""Server for resolve-garbage-data test."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()


def handle_resolve(msg_id, params):
    return {**(params or {}), 'detail': f'resolved by {args.name}'}


run_toy_server(
    name=args.name,
    capabilities={'completionProvider': {'resolveProvider': True}},
    request_handlers={'completionItem/resolve': handle_resolve},
)
