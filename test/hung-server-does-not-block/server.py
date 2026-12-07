#!/usr/bin/env python
"""Toy server for the hung-server scenarios: run_toy_server plus toy_options."""

from test2 import run_toy_server, toy_args

args = toy_args('s1')

run_toy_server(name=args.name, opts=args)
