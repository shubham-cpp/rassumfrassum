#!/usr/bin/env python
"""Toy server for the harness self-tests: run_toy_server plus toy_options."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument('--no-hover', action='store_true')
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name=args.name,
    capabilities={'hoverProvider': False} if args.no_hover else None,
    opts=args,
)
