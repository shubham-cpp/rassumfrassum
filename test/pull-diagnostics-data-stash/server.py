#!/usr/bin/env python
"""Server for pull-diagnostics-data-stash test."""

import argparse

from rassumfrassum.test2 import make_diagnostic, run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()


def handle_diagnostic(msg_id, params):
    diag = make_diagnostic(0, 0, 5, 1, f'pulled from {args.name}')
    if args.name == 's1':
        diag['data'] = {'x': 1}
    return {'kind': 'full', 'items': [diag]}


def handle_code_action(msg_id, params):
    diags = params['context']['diagnostics']
    ok = any(d.get('data') == {'x': 1} for d in diags)
    return [{'title': 'restored' if ok else 'lost'}]


caps = {
    'diagnosticProvider': {
        'interFileDependencies': False,
        'workspaceDiagnostics': False,
    }
}
if args.name == 's1':
    caps['codeActionProvider'] = True

run_toy_server(
    name=args.name,
    capabilities=caps,
    request_handlers={
        'textDocument/diagnostic': handle_diagnostic,
        'textDocument/codeAction': handle_code_action,
    },
)
