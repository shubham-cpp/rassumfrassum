#!/usr/bin/env python
"""Toy server for launch-error-missing-binary."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

args = toy_options(argparse.ArgumentParser()).parse_args()
run_toy_server(name='s1', opts=args)
