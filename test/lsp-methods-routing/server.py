#!/usr/bin/env python
"""Server for lsp-methods-routing: answers each method with its name."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--all', action='store_true')
parser.add_argument('--will-rename', action='store_true')
args = parser.parse_args()
NAME = args.name
FILTER = {'filters': [{'pattern': {'glob': '**/*.py'}}]}

caps: dict = {}
if args.all:
    caps = {
        'monikerProvider': True,
        'inlineValueProvider': True,
        'workspace': {
            'fileOperations': {
                'willCreate': FILTER,
                'willRename': FILTER,
                'willDelete': FILTER,
            },
            'textDocumentContent': {'schemes': ['rass']},
        },
    }
elif args.will_rename:
    caps = {'workspace': {'fileOperations': {'willRename': FILTER}}}


def edit(i, p):
    uri = f'file:///tmp/{NAME}.py'
    return {'changes': {uri: [{'range': None, 'newText': NAME}]}}


run_toy_server(
    name=NAME,
    capabilities=caps,
    request_handlers={
        'textDocument/moniker': lambda i, p: [{'identifier': NAME}],
        'textDocument/inlineValue': lambda i, p: [{'text': NAME}],
        'workspace/willCreateFiles': edit,
        'workspace/willRenameFiles': edit,
        'workspace/willDeleteFiles': edit,
        'workspace/textDocumentContent': lambda i, p: {'text': NAME},
    },
)
