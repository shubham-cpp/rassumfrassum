#!/usr/bin/env python
"""Toy server for the preset-routing scenarios.  --caps JSON is merged
over {'hoverProvider': True}; every answer names the server, so a
client can tell who replied.  --kinds JSON lists the code-action kinds
it offers (null = a kind-less action)."""

import argparse
import json

from rassumfrassum.test2 import run_toy_server, toy_options

parser = toy_options(argparse.ArgumentParser())
parser.add_argument('--name', required=True)
parser.add_argument('--caps', default='{}')
parser.add_argument('--kinds', default='[]')
args = parser.parse_args()
NAME = args.name
R0 = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 1}}


def edits(i, p):
    return [{'range': R0, 'newText': NAME}]


def actions(i, p):
    out = []
    for k in json.loads(args.kinds):
        a = {'title': f'{NAME} {k}', 'data': NAME}
        if k is not None:
            a['kind'] = k
        out.append(a)
    return out


def tagged(i, p):
    return {'from': NAME}


run_toy_server(
    name=NAME,
    capabilities=json.loads(args.caps),
    request_handlers={
        'textDocument/formatting': edits,
        'textDocument/rangeFormatting': edits,
        'textDocument/hover': lambda i, p: {
            'contents': {'kind': 'markdown', 'value': NAME}
        },
        'textDocument/inlayHint': lambda i, p: [
            {'position': R0['start'], 'label': NAME}
        ],
        'textDocument/codeLens': lambda i, p: [{'range': R0, 'data': NAME}],
        'textDocument/documentHighlight': lambda i, p: [{'range': R0}],
        'textDocument/rename': lambda i, p: {'changes': {}},
        'textDocument/codeAction': actions,
        'codeAction/resolve': lambda i, p: {**p, 'edit': {'changes': {}}},
        'tsserver/request': tagged,
        'textDocument/prepareRename': lambda i, p: {
            'range': R0,
            'placeholder': NAME,
        },
        'textDocument/semanticTokens/full': lambda i, p: {
            'resultId': NAME,
            'data': [],
        },
        'callHierarchy/incomingCalls': lambda i, p: [
            {'from': {**p['item'], 'name': NAME}, 'fromRanges': []}
        ],
        'textDocument/diagnostic': lambda i, p: {
            'kind': 'full',
            'items': [{'range': R0, 'message': NAME}],
        },
        'textDocument/fooBar': tagged,
    },
    opts=args,
)
