#!/usr/bin/env python
"""Toy server for check-crash: --marker prints a line to stderr first."""

import argparse
import sys

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
parser.add_argument('--name', default='toy')
parser.add_argument('--marker')
opts = parser.parse_args()
if opts.marker:
    print(opts.marker, file=sys.stderr, flush=True)
run_toy_server(name=opts.name, opts=opts)
