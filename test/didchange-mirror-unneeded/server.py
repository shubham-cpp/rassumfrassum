#!/usr/bin/env python
"""Server for didchange-mirror-unneeded: tells the client each
didChange it gets, as 'test/gotChange {name, params}'."""

from test2 import run_toy_server, toy_args

from rassumfrassum.json import write_message_sync

args = toy_args(text_document_sync=2)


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
