#!/usr/bin/env python
"""Server for no-double-reply-race: answers hover at once."""

from test2 import run_toy_server, toy_args

opts = toy_args('toy')
run_toy_server(name=opts.name, opts=opts)
