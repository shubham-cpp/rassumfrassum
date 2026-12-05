#!/usr/bin/env python
"""Server for lifecycle-shutdown-exit: run_toy_server plus toy_options,
and two ways to answer 'shutdown' badly:

  --shutdown-delay-ms N    answer 'shutdown' N ms late
  --never-answer-shutdown  never answer it
"""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument('--shutdown-delay-ms', type=int, default=0)
parser.add_argument('--never-answer-shutdown', action='store_true')
toy_options(parser)
args = parser.parse_args()


def shutdown(msg_id, _params, send):
    """A raw handler: no task, so the toy never waits on it at exit."""
    if args.never_answer_shutdown:
        return
    reply = {'jsonrpc': '2.0', 'id': msg_id, 'result': None}
    asyncio.get_running_loop().call_later(
        args.shutdown_delay_ms / 1000, send, reply
    )


raw = {}
if args.shutdown_delay_ms or args.never_answer_shutdown:
    raw['shutdown'] = shutdown

run_toy_server(name=args.name, opts=args, raw_request_handlers=raw)
