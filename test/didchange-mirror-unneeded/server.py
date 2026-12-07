#!/usr/bin/env python
"""Server for didchange-mirror-unneeded: tells the client each
didChange it gets, as 'test/gotChange {name, params}'."""

from test2 import notify_sync, run_toy_server, toy_args

args = toy_args(text_document_sync=2)


def did_change(params):
    notify_sync('test/gotChange', {'name': args.name, 'params': params})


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
