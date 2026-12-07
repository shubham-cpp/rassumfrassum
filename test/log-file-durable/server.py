#!/usr/bin/env python
"""Toy server for log-file-durable."""

from test2 import run_toy_server, toy_args

args = toy_args()
run_toy_server(name=args.name, opts=args)
