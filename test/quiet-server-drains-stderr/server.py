#!/usr/bin/env python
"""Server for quiet-server-drains-stderr test.

Writes 300 KB to stderr before serving, more than a pipe plus the
asyncio reader buffer hold, so it blocks unless rass reads stderr.
"""

import sys

from rassumfrassum.test2 import run_toy_server

line = 'QUIETMARK ' + 'x' * 89 + '\n'
for _ in range(3000):
    sys.stderr.write(line)
sys.stderr.flush()

run_toy_server(name='noisy')
