#!/usr/bin/env python
"""Server for no-double-reply-race: answers hover at once."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', default='toy')
opts = parser.parse_args()
run_toy_server(name=opts.name, opts=opts)
