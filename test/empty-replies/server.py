#!/usr/bin/env python
"""Server for empty-replies: with --caps, advertises and answers empty."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--caps', action='store_true')
args = parser.parse_args()

CAPS = {
    'completionProvider': {},
    'codeActionProvider': True,
    'referencesProvider': True,
    'diagnosticProvider': {
        'interFileDependencies': False,
        'workspaceDiagnostics': False,
    },
}


def null(msg_id, params):
    return None


run_toy_server(
    name=args.name,
    capabilities=CAPS if args.caps else {},
    request_handlers={
        'textDocument/completion': null,
        'textDocument/codeAction': lambda i, p: [],
        'textDocument/references': null,
        'textDocument/diagnostic': lambda i, p: {'kind': 'full', 'items': []},
    }
    if args.caps
    else {},
)
