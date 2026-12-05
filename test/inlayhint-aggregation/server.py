#!/usr/bin/env python
"""Server for inlayhint-aggregation: a few hints each, some at the
same position; s2's 'a' duplicates s1's as label parts."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--no-resolve', action='store_true')
args = parser.parse_args()
NAME = args.name


def hint(line, char, label, data=None):
    h = {'position': {'line': line, 'character': char}, 'label': label}
    h['kind'] = 1
    if data is not None:
        h['data'] = data
    return h


HINTS = {
    's1': [hint(1, 0, 'b', {'n': 'b'}), hint(0, 5, 'a', {'n': 'a'})],
    's2': [
        hint(0, 5, [{'value': 'a'}]),  # s1's 'a' again
        hint(0, 5, 'd', 'dd'),
        hint(0, 2, 'c'),
    ],
}


def resolve(msg_id, params):
    return {**params, 'tooltip': f'{NAME} got {params.get("data")!r}'}


caps: dict = {'textDocumentSync': {'openClose': True, 'change': 1}}
caps['inlayHintProvider'] = (
    True if args.no_resolve else {'resolveProvider': True}
)
run_toy_server(
    name=NAME,
    capabilities=caps,
    request_handlers={
        'textDocument/inlayHint': lambda i, p: HINTS[NAME],
        'inlayHint/resolve': resolve,
    },
)
