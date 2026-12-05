#!/usr/bin/env python
"""Toy server for server-stderr-modes.

--long N: write one N-byte line 'LONG…' to stderr at start.
--mark M: print M to stderr when 'initialized' arrives.
--spew N: write N bytes of stderr (lines of 100) before serving, so an
    undrained pipe blocks the server before it answers initialize.
"""

import argparse
import sys

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', required=True)
parser.add_argument('--long', type=int, default=0)
parser.add_argument('--mark', default=None)
parser.add_argument('--spew', type=int, default=0)
args = parser.parse_args()

if args.long:
    sys.stderr.write('LONG' + 'x' * (args.long - 4) + '\n')
    sys.stderr.flush()
for _ in range(args.spew // 100):
    sys.stderr.write('s' * 99 + '\n')
sys.stderr.flush()


def on_initialized(_params) -> None:
    if args.mark:
        print(args.mark, file=sys.stderr, flush=True)


run_toy_server(
    name=args.name,
    opts=args,
    notification_handlers={'initialized': on_initialized},
)
