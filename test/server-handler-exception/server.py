#!/usr/bin/env python
"""Server for server-handler-exception: run_toy_server, plus

- on the client notification 'test/sendBoom', it sends the
  notification 'boom';
- on 'test/sendJunk', it sends the non-object message [1];
- on 'test/sendBadJson', it sends a frame whose body is '{bad';
- it answers 'textDocument/definition' with one location."""

import argparse
import sys

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
toy_options(parser)
args = parser.parse_args()

LOC = {
    'uri': 'file:///tmp/rass-boom/a.py',
    'range': {
        'start': {'line': 0, 'character': 0},
        'end': {'line': 0, 'character': 1},
    },
}


def send_boom(_params):
    write_message_sync(
        {'jsonrpc': '2.0', 'method': 'boom', 'params': {'from': args.name}}
    )


def send_junk(_params):
    write_message_sync([1])


def send_bad_json(_params):
    sys.stdout.buffer.write(b'Content-Length: 4\r\n\r\n{bad')
    sys.stdout.buffer.flush()


run_toy_server(
    name=args.name,
    opts=args,
    capabilities={'definitionProvider': True},
    request_handlers={'textDocument/definition': lambda _id, _p: [LOC]},
    notification_handlers={
        'test/sendBoom': send_boom,
        'test/sendJunk': send_junk,
        'test/sendBadJson': send_bad_json,
    },
)
