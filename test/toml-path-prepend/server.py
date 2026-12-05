#!/usr/bin/env python
"""Toy server with the harness options (--record, --report-env, ...)."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
run_toy_server(name='s1', opts=parser.parse_args())
