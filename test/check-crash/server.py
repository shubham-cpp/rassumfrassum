#!/usr/bin/env python
"""Toy server for check-crash: --marker prints a line to stderr first."""

import sys

from test2 import run_toy_server, toy_args

opts = toy_args('toy', marker=None)
if opts.marker:
    print(opts.marker, file=sys.stderr, flush=True)
run_toy_server(name=opts.name, opts=opts)
