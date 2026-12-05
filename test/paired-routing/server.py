#!/usr/bin/env python
"""Server for paired-routing: answers every request with its name."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--rename', action='store_true')
parser.add_argument('--will-save', action='store_true')
args = parser.parse_args()

caps: dict = {'textDocumentSync': {'openClose': True, 'change': 1}}
if args.rename:
    caps['renameProvider'] = True
if args.will_save:
    caps['textDocumentSync']['willSaveWaitUntil'] = True


def edits(msg_id, params):
    return [{'range': None, 'newText': args.name}]


run_toy_server(
    name=args.name,
    capabilities=caps,
    request_handlers={
        'textDocument/rename': lambda i, p: {'changes': {'who': args.name}},
        'textDocument/willSaveWaitUntil': edits,
    },
)
