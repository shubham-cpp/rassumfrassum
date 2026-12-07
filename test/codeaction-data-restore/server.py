#!/usr/bin/env python
"""Server for codeaction-data-restore: s1 and s2 publish equal-text
diagnostics with their own data; a code action reports the data each
context diagnostic arrived with."""

import json

from test2 import notify_sync, run_toy_server, toy_args

args = toy_args()
NAME = args.name


def rng(line, a, b):
    return {
        'start': {'line': line, 'character': a},
        'end': {'line': line, 'character': b},
    }


DIAGS = {
    's1': [
        {
            'range': rng(0, 0, 5),
            'severity': 2,
            'code': 401,
            'message': 'unused x',
            'tags': [1],
            'data': {'fix': 1},
        },
        {'range': rng(1, 0, 1), 'severity': 1, 'message': 'no data'},
    ],
    's2': [
        {
            'range': rng(0, 0, 5),
            'severity': 1,
            'code': '401',
            'message': 'unused x',
            'source': 's2tool',
            'data': {'s2': 2},
        },
    ],
}


def did_open(params):
    notify_sync(
        'textDocument/publishDiagnostics',
        {
            'uri': params['textDocument']['uri'],
            'diagnostics': DIAGS[NAME],
        },
    )


def code_action(msg_id, params):
    seen = [d.get('data', '-') for d in params['context']['diagnostics']]
    return [{'title': json.dumps({NAME: seen}), 'kind': 'quickfix'}]


run_toy_server(
    name=NAME,
    capabilities={
        'textDocumentSync': {'openClose': True, 'change': 1},
        'codeActionProvider': True,
    },
    request_handlers={'textDocument/codeAction': code_action},
    notification_handlers={'textDocument/didOpen': did_open},
)
