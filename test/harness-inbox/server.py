#!/usr/bin/env python
"""Server for harness-inbox: sends a notification just before each hover reply."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()
count = 0


def handle_hover(msg_id, params, send_message):
    global count
    count += 1
    send_message(
        {'jsonrpc': '2.0', 'method': 'custom/early', 'params': {'n': count}}
    )
    send_message(
        {
            'jsonrpc': '2.0',
            'id': msg_id,
            'result': {'contents': f'hover {count}'},
        }
    )


run_toy_server(
    name=args.name,
    capabilities={'hoverProvider': True},
    raw_request_handlers={'textDocument/hover': handle_hover},
)
