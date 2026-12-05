#!/usr/bin/env python
"""Toy server for crash-notify: silent on stderr, except that on
didSave it writes STDERR_LINE (if any) and a blank line there, then
exits 3."""

import argparse
import os
import sys

from rassumfrassum import test2

# The toy logs to stderr; this server writes only STDERR_LINE there
test2.log = lambda *_args: None


def die(_params):
    if line := os.environ.get('STDERR_LINE'):
        # A blank line last: the tail is the last non-empty line
        print(line, '', sep='\n', file=sys.stderr, flush=True)
    os._exit(3)


parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--die-on-save', action='store_true')
args = parser.parse_args()

test2.run_toy_server(
    name=args.name,
    capabilities={
        'textDocumentSync': {'openClose': True, 'change': 1, 'save': True}
    },
    notification_handlers=(
        {'textDocument/didSave': die} if args.die_on_save else {}
    ),
)
