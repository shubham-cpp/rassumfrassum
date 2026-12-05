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


def completion(msg_id, params):
    items = []
    for kind, data in DATAS.items():
        item = {'label': f'{NAME}-{kind}', 'sortText': f'{NAME}{kind}'}
        if data != ABSENT:
            item['data'] = data
        items.append(item)
    return {'isIncomplete': False, 'items': items}


def resolve(msg_id, params):
    data = params.get('data', ABSENT)
    # Who resolved, what data reached it, and whether the fields Kate
    # does not send back came from the stash
    return {**params, 'detail': f'{NAME}|{data!r}|{params.get("sortText")}'}


caps: dict = {'textDocumentSync': {'openClose': True, 'change': 2}}
caps['completionProvider'] = (
    {} if args.no_resolve else {'resolveProvider': True}
)
run_toy_server(
    name=NAME,
    capabilities=caps,
    request_handlers={
        'textDocument/completion': completion,
        'completionItem/resolve': resolve,
    },
)
