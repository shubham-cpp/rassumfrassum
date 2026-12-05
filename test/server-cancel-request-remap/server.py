#!/usr/bin/env python
"""Server for server-cancel-request-remap.  On 'test/askThenCancel' it
sends workspace/configuration with id 42, then cancels id 42, then
cancels id 77, which it never sent.  On 'test/cancelAgain' it cancels
id 42 again (already answered)."""

import argparse

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
toy_options(parser)
args = parser.parse_args()


def ask_then_cancel(_params):
    for msg in (
        {
            'id': 42,
            'method': 'workspace/configuration',
            'params': {'items': [{'section': 'x'}]},
        },
        {'method': '$/cancelRequest', 'params': {'id': 42}},
        {'method': '$/cancelRequest', 'params': {'id': 77}},
    ):
        write_message_sync({'jsonrpc': '2.0', **msg})


run_toy_server(
    name=args.name,
    opts=args,
    notification_handlers={
        'test/askThenCancel': ask_then_cancel,
        'test/cancelAgain': lambda _p: write_message_sync(
            {
                'jsonrpc': '2.0',
                'method': '$/cancelRequest',
                'params': {'id': 42},
            }
        ),
    },
)
