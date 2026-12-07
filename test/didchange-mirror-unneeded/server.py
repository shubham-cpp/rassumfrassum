#!/usr/bin/env python
"""Server for didchange-mirror-unneeded: tells the client each
didChange it gets, as 'test/gotChange {name, params}'."""

import argparse

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--text-document-sync', type=int, default=2)
args = parser.parse_args()


def did_change(params):
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'method': 'test/gotChange',
            'params': {'name': args.name, 'params': params},
        }
    )


run_toy_server(
    name=args.name,
    capabilities={
        'textDocumentSync': {
            'openClose': True,
            'change': args.text_document_sync,
        }
    },
    notification_handlers={'textDocument/didChange': did_change},
)
