#!/usr/bin/env python
"""Toy server for check-logmessage.  --log: after initialized, send
logMessage types 1, 2 and 3, a showMessage type 1, then 250 type-4
logMessages.  --diags: on didOpen, publish the same two diagnostics twice."""

import argparse

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
parser.add_argument('--name', default='toy')
parser.add_argument('--log', action='store_true')
parser.add_argument('--diags', action='store_true')
opts = parser.parse_args()


def note(method, params):
    write_message_sync({'jsonrpc': '2.0', 'method': method, 'params': params})


def on_initialized(params):
    for t, text in (
        (1, 'CHECK-LM-ERR'),
        (2, 'CHECK-LM-WARN'),
        (3, 'CHECK-LM-INFO'),
    ):
        note('window/logMessage', {'type': t, 'message': text})
    note('window/showMessage', {'type': 1, 'message': 'CHECK-LM-SHOW'})
    for i in range(250):
        note('window/logMessage', {'type': 4, 'message': f'CHECK-LM-LOG-{i}'})


def on_open(params):
    uri = params['textDocument']['uri']
    rng = {
        'start': {'line': 0, 'character': 0},
        'end': {'line': 0, 'character': 1},
    }
    diags = [
        {'range': rng, 'message': f'd{i}', 'severity': 2} for i in range(2)
    ]
    for _ in range(2):  # the second replaces the first
        note(
            'textDocument/publishDiagnostics',
            {'uri': uri, 'diagnostics': diags},
        )


handlers = {}
if opts.log:
    handlers['initialized'] = on_initialized
if opts.diags:
    handlers['textDocument/didOpen'] = on_open
run_toy_server(name=opts.name, notification_handlers=handlers, opts=opts)
