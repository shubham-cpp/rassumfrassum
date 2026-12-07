#!/usr/bin/env python
"""Server for file-ops-filters: --caps is its capabilities as JSON;
every workspace/will*Files gets an empty WorkspaceEdit."""

import argparse
import json

from test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--caps', type=json.loads, required=True)
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    opts=args,
    capabilities=args.caps,
    request_handlers={
        f'workspace/will{op}Files': lambda _id, _p: {'changes': {}}
        for op in ('Create', 'Rename', 'Delete')
    },
)
