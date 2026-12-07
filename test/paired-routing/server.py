#!/usr/bin/env python
"""Server for paired-routing: answers every request with its name."""

from test2 import run_toy_server, toy_args

args = toy_args(
    rename=True, prepare=True, will_save=True, ranges=True, code_lens=True
)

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
