#!/usr/bin/env python
"""Server for hover-grace: the hover's line picks the case.

0: s1 after 500 ms, s2 at once; 1: s1 at once, s2 after 600 ms;
2: s1 after 500 ms, s2 null at once; 3: s1 null at once, s2 after
500 ms (scaled_ms values in $D500, $D600)."""

import argparse
import asyncio
import os

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()
NAME = args.name
D500, D600 = int(os.environ['D500']), int(os.environ['D600'])
# line -> (s1's delay ms, s1 null?, s2's delay ms, s2 null?)
CASES = {
    0: (D500, False, 0, False),
    1: (0, False, D600, False),
    2: (D500, False, 0, True),
    3: (0, True, D500, False),
}


def hover(msg_id, params, send):
    d1, n1, d2, n2 = CASES[params['position']['line']]
    delay, null = (d1, n1) if NAME == 's1' else (d2, n2)
    result = None if null else {'contents': {'kind': 'markdown', 'value': NAME}}
    msg = {'jsonrpc': '2.0', 'id': msg_id, 'result': result}
    asyncio.get_running_loop().call_later(delay / 1000, send, msg)


run_toy_server(
    name=NAME,
    opts=args,
    raw_request_handlers={'textDocument/hover': hover},
)
