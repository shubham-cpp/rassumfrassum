#!/usr/bin/env python
"""Toy server for check-json-stdout-clean: chatters on stderr."""

import sys

from rassumfrassum.test2 import run_toy_server

print('CHATTER: server starting', file=sys.stderr, flush=True)
run_toy_server(name='chatty', capabilities={'hoverProvider': True})
