#!/usr/bin/env python
"""Server for codeaction-data-restore: s1 and s2 publish equal-text
diagnostics with their own data; a code action reports the data each
context diagnostic arrived with."""

import argparse
import json

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()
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
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'method': 'textDocument/publishDiagnostics',
            'params': {
                'uri': params['textDocument']['uri'],
                'diagnostics': DIAGS[NAME],
            },
        }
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
