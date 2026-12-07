#!/usr/bin/env python
"""Toy server for the harness self-tests: run_toy_server plus toy_options."""

from test2 import run_toy_server, toy_args

args = toy_args('s1', no_hover=True)

run_toy_server(
    name=args.name,
    capabilities={'hoverProvider': False} if args.no_hover else None,
    opts=args,
)
