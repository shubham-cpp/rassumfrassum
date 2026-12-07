#!/usr/bin/env python
"""Server for drop-tardy-notification and late-diagnostics-from-s2"""

import time

from test2 import make_diagnostic, notify_sync, run_toy_server, toy_args

args = toy_args(delay_diagnostics=0)


def handle_didopen(params):
    text_doc = params.get('textDocument', {})
    uri = text_doc.get('uri', 'file:///unknown')
    if args.delay_diagnostics > 0:
        time.sleep(args.delay_diagnostics / 1000.0)
    notify_sync(
        'textDocument/publishDiagnostics',
        {
            'uri': uri,
            'diagnostics': [
                make_diagnostic(
                    0,
                    0,
                    5,
                    1,
                    f'An example error from {args.name}',
                    args.name,
                ),
                make_diagnostic(
                    0,
                    7,
                    12,
                    2,
                    f'An example warning from {args.name}',
                    args.name,
                ),
            ],
        },
    )


run_toy_server(
    name=args.name,
    notification_handlers={'textDocument/didOpen': handle_didopen},
)
