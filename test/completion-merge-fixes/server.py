#!/usr/bin/env python
"""Server for completion-merge-fixes.  s1 sends itemDefaults
(editRange, data, commitCharacters with applyKind Merge); s2 a plain
incomplete list.  Resolve reports the data it got in `detail` and
the keys it got in `seen`.  --own adds an item with its own data."""

import argparse
import json

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--own', action='store_true')
args = parser.parse_args()
S1 = args.name == 's1'
R = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 2}}


def completion(_id, params):
    if not S1:
        return {'isIncomplete': True, 'items': [{'label': 'b1'}]}
    return {
        'isIncomplete': False,
        'itemDefaults': {
            'editRange': R,
            'data': {'d': 1},
            'commitCharacters': ['('],
        },
        'applyKind': {'commitCharacters': 2},
        'items': [
            {'label': 'a1'},
            {'label': 'a2', 'commitCharacters': [')'], 'textEditText': 'A2'},
        ]
        + ([{'label': 'a3', 'data': {'own': 3}}] if args.own else []),
    }


def resolve(_id, item):
    return {
        **item,
        'detail': f'{args.name}:{json.dumps(item.get("data"))}',
        'seen': sorted(item),
    }


run_toy_server(
    name=args.name,
    capabilities={
        'completionProvider': {
            'resolveProvider': True,
            'allCommitCharacters': ['.'] if S1 else [';'],
        }
    },
    request_handlers={
        'textDocument/completion': completion,
        'completionItem/resolve': resolve,
    },
)
