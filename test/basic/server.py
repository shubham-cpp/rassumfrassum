#!/usr/bin/env python
"""Server for basic test"""

from test2 import make_diagnostic, notify_sync, run_toy_server, toy_args

args = toy_args()


def handle_didopen(params):
    text_doc = params.get('textDocument', {})
    uri = text_doc.get('uri', 'file:///unknown')
    notify_sync(
        'textDocument/publishDiagnostics',
        {
            'uri': uri,
            'diagnostics': [
                make_diagnostic(
                    0, 0, 5, 1, f'An example error from {args.name}'
                ),
                make_diagnostic(
                    0, 7, 12, 2, f'An example warning from {args.name}'
                ),
            ],
        },
    )


run_toy_server(
    name=args.name,
    notification_handlers={'textDocument/didOpen': handle_didopen},
)
