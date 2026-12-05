#!/usr/bin/env python
"""Toy server for multiplexer-in-process (accepts toy_options flags)."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
run_toy_server(
    name='toy', capabilities={'hoverProvider': True}, opts=parser.parse_args()
)
