#!/usr/bin/env python
"""Server for serverinfo-merge test"""

from test2 import run_toy_server, toy_args

args = toy_args(version='1.0.0')

run_toy_server(name=args.name, version=args.version)
