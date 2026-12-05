#!/usr/bin/env python
"""Server for initialize-processid: reports, in its capabilities,
whether 'processId' in initialize is its parent's pid (rass's)."""

import argparse
import os

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
toy_options(parser)
args = parser.parse_args()


def initialize(_msg_id, params):
    got = (params or {}).get('processId')
    return {
        'capabilities': {
            'hoverProvider': True,
            'experimental': {'processIdIsParent': got == os.getppid()},
        },
        'serverInfo': {'name': args.name, 'version': '1.0.0'},
    }


run_toy_server(
    name=args.name, opts=args, request_handlers={'initialize': initialize}
)
