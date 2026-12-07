#!/usr/bin/env python
"""Toy server for server-env-cwd: also writes its cwd to --cwd-file."""

import os

from test2 import run_toy_server, toy_args

args = toy_args('toy', cwd_file=None)
if args.cwd_file:
    with open(args.cwd_file, 'w', encoding='utf-8') as f:
        f.write(os.getcwd())
run_toy_server(name=args.name, opts=args)
