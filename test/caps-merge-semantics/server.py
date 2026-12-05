#!/usr/bin/env python
"""Server for caps-merge-semantics: s1 and s2 advertise conflicting
capabilities."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', required=True)
args = parser.parse_args()

CAPS = {
    's1': {
        'definitionProvider': False,
        'referencesProvider': False,
        'completionProvider': {
            'triggerCharacters': ['.'],
            'allCommitCharacters': ['('],
        },
        'codeActionProvider': {'codeActionKinds': ['quickfix']},
        'signatureHelpProvider': {'triggerCharacters': ['(']},
        'renameProvider': {'prepareProvider': True, 'workDoneProgress': True},
        'executeCommandProvider': {'commands': ['a', 'b']},
        'textDocumentSync': {'openClose': True, 'change': 1},
    },
    's2': {
        'definitionProvider': {'workDoneProgress': True},
        'referencesProvider': False,
        'completionProvider': {
            'triggerCharacters': [':', '.'],
            'resolveProvider': True,
            'allCommitCharacters': [';'],
            'workDoneProgress': True,
        },
        'codeActionProvider': True,
        'signatureHelpProvider': {'triggerCharacters': [',', '(']},
        'renameProvider': True,
        'executeCommandProvider': {'commands': ['b', 'c']},
        'inlayHintProvider': {'resolveProvider': True},
        'colorProvider': {'workDoneProgress': True},
        'textDocumentSync': {'openClose': True, 'change': 2, 'willSave': True},
    },
}

run_toy_server(
    name=args.name,
    capabilities=CAPS[args.name],
    request_handlers={
        'workspace/executeCommand': lambda i, p: args.name,
        'textDocument/documentColor': lambda i, p: [args.name],
    },
    opts=args,
)
