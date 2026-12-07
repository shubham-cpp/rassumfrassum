#!/usr/bin/env python
"""The plain toy server: run_toy_server with the toy_options flags
(--name defaults to s1).  Scenarios that need nothing more run
../toy.py."""

from test2 import run_toy_server, toy_args

args = toy_args('s1')
run_toy_server(name=args.name, opts=args)
