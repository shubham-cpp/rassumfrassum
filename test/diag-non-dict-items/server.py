#!/usr/bin/env python
"""Server for diag-non-dict-items: on didOpen it publishes a list
holding a non-object next to a real diagnostic without a source."""

from test2 import make_diagnostic, run_toy_server, toy_args

from rassumfrassum.json import write_message_sync

args = toy_args()


def did_open(params):
    diag = make_diagnostic(0, 0, 1, 1, 'real')
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'method': 'textDocument/publishDiagnostics',
            'params': {
                'uri': params['textDocument']['uri'],
                'diagnostics': ['junk', diag],
            },
        }
    )


run_toy_server(
    name=args.name,
    capabilities={'textDocumentSync': {'openClose': True, 'change': 1}},
    notification_handlers={'textDocument/didOpen': did_open},
)
