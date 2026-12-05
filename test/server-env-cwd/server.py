#!/usr/bin/env python
"""Toy server for server-env-cwd: also writes its cwd to --cwd-file."""

import argparse
import os

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='toy')
parser.add_argument('--cwd-file')
toy_options(parser)
args = parser.parse_args()
if args.cwd_file:
    with open(args.cwd_file, 'w', encoding='utf-8') as f:
        f.write(os.getcwd())
run_toy_server(name=args.name, opts=args)
