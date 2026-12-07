#!/usr/bin/env python
"""Server for server-request test: the toy server, driven by run.sh's
--request-after-init and --expect-response flags."""

from test2 import run_toy_server, toy_args

args = toy_args()

run_toy_server(name=args.name, opts=args)
