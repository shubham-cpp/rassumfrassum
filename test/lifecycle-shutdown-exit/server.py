#!/usr/bin/env python
"""Server for lifecycle-shutdown-exit and shutdown-ms-reported: run_toy_server plus toy_options,
and two ways to answer 'shutdown' badly:

  --shutdown-delay-ms N    answer 'shutdown' N ms late
  --never-answer-shutdown  never answer it
"""

import asyncio

from test2 import run_toy_server, toy_args

args = toy_args('s1', shutdown_delay_ms=0, never_answer_shutdown=True)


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
