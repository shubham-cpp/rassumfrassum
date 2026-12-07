#!/usr/bin/env python
"""Server for diag-version-zero: on didOpen it publishes "stale" for
version 0, then "fresh" for the opened version."""

import argparse

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import make_diagnostic, run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()


def publish(uri, version, message):
    diag = make_diagnostic(0, 0, 1, 1, message, args.name)
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'method': 'textDocument/publishDiagnostics',
            'params': {'uri': uri, 'version': version, 'diagnostics': [diag]},
        }
    )


def did_open(params):
    doc = params['textDocument']
    publish(doc['uri'], 0, 'stale')
    publish(doc['uri'], doc['version'], 'fresh')


run_toy_server(
    name=args.name,
    capabilities={'textDocumentSync': {'openClose': True, 'change': 1}},
    notification_handlers={'textDocument/didOpen': did_open},
)
