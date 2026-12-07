#!/usr/bin/env python
"""Server for diag-non-dict-items: on didOpen it publishes a list
holding a non-object next to a real diagnostic without a source."""

from test2 import make_diagnostic, notify_sync, run_toy_server, toy_args

args = toy_args()


def did_open(params):
    diag = make_diagnostic(0, 0, 1, 1, 'real')
    notify_sync(
        'textDocument/publishDiagnostics',
        {
            'uri': params['textDocument']['uri'],
            'diagnostics': ['junk', diag],
        },
    )


run_toy_server(
    name=args.name,
    capabilities={'textDocumentSync': {'openClose': True, 'change': 1}},
    notification_handlers={'textDocument/didOpen': did_open},
)
