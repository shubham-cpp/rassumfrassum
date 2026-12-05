#!/usr/bin/env python
"""Server for lifecycle-shutdown-exit: run_toy_server plus toy_options."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    opts=args,
)
