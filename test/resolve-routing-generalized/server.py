#!/usr/bin/env python
"""Server for resolve-routing-generalized: completion items with every
kind of `data`; resolve says who got what."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--no-resolve', action='store_true')
args = parser.parse_args()
NAME = args.name
ABSENT = 'ABSENT'
DATAS = {'int': 7, 'str': 'x', 'dict': {'k': NAME}, 'none': ABSENT}


def items(key):
    """One item per kind of data, named by KEY."""
    out = []
    for kind, data in DATAS.items():
        item = {key: f'{NAME}-{kind}', 'sortText': f'{NAME}{kind}'}
        if data != ABSENT:
            item['data'] = data
        out.append(item)
    return out


def completion(msg_id, params):
    return {'isIncomplete': False, 'items': items('label')}


def code_action(msg_id, params):
    # Actions carry a command; a bare Command has no data
    out = items('title')
    for a in out:
        a['command'] = {'title': 'fix', 'command': f'{NAME}.cmd'}
    return [*out, {'title': f'{NAME} bare', 'command': f'{NAME}.bare'}]


def inlay_hint(msg_id, params):
    out = items('label')
    for i, h in enumerate(out):
        h['position'] = {'line': 0, 'character': i}
    return out


def execute(msg_id, params):
    return f'{NAME} ran {params["command"]}'


def resolve(msg_id, params):
    data = params.get('data', ABSENT)
    # Who resolved, what data reached it, and whether the fields Kate
    # does not send back came from the stash
    return {
        **params,
        'detail': f'{NAME}|{data!r}|{params.get("sortText")}',
        'command': {'title': 'r', 'command': f'{NAME}.resolved'},
    }


caps: dict = {'textDocumentSync': {'openClose': True, 'change': 2}}
RESOLVE = {} if args.no_resolve else {'resolveProvider': True}
caps['completionProvider'] = RESOLVE
caps['codeActionProvider'] = RESOLVE
caps['inlayHintProvider'] = RESOLVE
caps['workspaceSymbolProvider'] = RESOLVE
run_toy_server(
    name=NAME,
    capabilities=caps,
    request_handlers={
        'textDocument/completion': completion,
        'completionItem/resolve': resolve,
        'textDocument/codeAction': code_action,
        'codeAction/resolve': resolve,
        'workspace/executeCommand': execute,
        'textDocument/inlayHint': inlay_hint,
        'inlayHint/resolve': resolve,
        'workspace/symbol': lambda i, p: items('name'),
        'workspaceSymbol/resolve': resolve,
    },
)
