#!/usr/bin/env python
"""Toy server for check-ok: --name sets serverInfo.name;
--no-server-info leaves it out."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
parser.add_argument('--name', default='toy')
parser.add_argument('--no-server-info', action='store_true')
opts = parser.parse_args()
handlers = {}
if opts.no_server_info:
    handlers['initialize'] = lambda msg_id, params: {
        'capabilities': {'hoverProvider': True}
    }
run_toy_server(
    name=opts.name,
    capabilities={'hoverProvider': True},
    request_handlers=handlers,
    opts=opts,
)
