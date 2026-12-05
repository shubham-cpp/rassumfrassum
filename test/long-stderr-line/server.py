#!/usr/bin/env python
"""Server for long-stderr-line test.

Writes one 200 KiB stderr line (more than the 64 KiB asyncio line
limit), then 300 KB of ordinary lines (more than a pipe holds), then a
marker, all before serving.
"""

import sys

from rassumfrassum.test2 import run_toy_server

sys.stderr.write('LONGLINE' + 'y' * (200 * 1024) + '\n')
for _ in range(3000):
    sys.stderr.write('filler ' + 'x' * 92 + '\n')
sys.stderr.write('AFTERMARK\n')
sys.stderr.flush()

run_toy_server(name='longline')
