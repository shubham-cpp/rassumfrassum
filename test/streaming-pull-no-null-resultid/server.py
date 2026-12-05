#!/usr/bin/env python
"""
Server for streaming-pull-no-null-resultid: rejects a pull whose
previousResultId is null, like tsgo does, and reports what it got.
"""

import argparse

from rassumfrassum.test2 import make_diagnostic, run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()


def handle_diagnostic(msg_id, params, send_message):
    if 'previousResultId' in params and params['previousResultId'] is None:
        send_message(
            {
                'jsonrpc': '2.0',
                'id': msg_id,
                'error': {'code': -32602, 'message': 'previousResultId: null'},
            }
        )
        return
    prev = params.get('previousResultId', 'absent')
    diag = make_diagnostic(0, 0, 1, 1, f'prev={prev}')
    send_message(
        {
            'jsonrpc': '2.0',
            'id': msg_id,
            'result': {'kind': 'full', 'resultId': 'r1', 'items': [diag]},
        }
    )


run_toy_server(
    name=args.name,
    capabilities={
        'textDocumentSync': 1,
        'diagnosticProvider': {
            'interFileDependencies': False,
            'workspaceDiagnostics': False,
        },
    },
    raw_request_handlers={'textDocument/diagnostic': handle_diagnostic},
)
