#!/usr/bin/env python
"""Server for paired-routing: answers every request with its name."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--rename', action='store_true')
parser.add_argument('--prepare', action='store_true')
parser.add_argument('--will-save', action='store_true')
parser.add_argument('--ranges', action='store_true')
parser.add_argument('--code-lens', action='store_true')
args = parser.parse_args()

caps: dict = {'textDocumentSync': {'openClose': True, 'change': 1}}
if args.rename:
    caps['renameProvider'] = {'prepareProvider': True} if args.prepare else True
if args.will_save:
    caps['textDocumentSync']['willSaveWaitUntil'] = True
if args.ranges:
    caps['documentRangeFormattingProvider'] = {'rangesSupport': True}
if args.code_lens:
    caps['codeLensProvider'] = {'resolveProvider': True}
NAME = args.name


def edits(msg_id, params):
    return [{'range': None, 'newText': NAME}]


run_toy_server(
    name=NAME,
    capabilities=caps,
    request_handlers={
        'textDocument/rename': lambda i, p: {'changes': {'who': NAME}},
        'textDocument/prepareRename': lambda i, p: {'placeholder': NAME},
        'textDocument/willSaveWaitUntil': edits,
        'textDocument/rangeFormatting': edits,
        'textDocument/rangesFormatting': edits,
        'codeLens/resolve': lambda i, p: {**p, 'command': {'title': NAME}},
    },
)
