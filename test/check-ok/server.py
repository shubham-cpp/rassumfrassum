#!/usr/bin/env python
"""Toy server for check-ok: --name sets serverInfo.name."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
parser.add_argument('--name', default='toy')
opts = parser.parse_args()
run_toy_server(
    name=opts.name,
    capabilities={'hoverProvider': True},
    opts=opts,
)
