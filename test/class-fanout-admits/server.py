#!/usr/bin/env python
"""Server for class-fanout-admits: records the hovers it receives."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()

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
