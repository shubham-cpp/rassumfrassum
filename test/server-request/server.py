#!/usr/bin/env python
"""Server for server-request test: the toy server, driven by run.sh's
--request-after-init and --expect-response flags."""

import argparse

from test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()

run_toy_server(name=args.name, opts=args)
