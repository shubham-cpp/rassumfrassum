#!/usr/bin/env python
"""Server for initialize-minimal-capabilities test."""

from test2 import run_toy_server, toy_args

args = toy_args()

run_toy_server(name=args.name)
