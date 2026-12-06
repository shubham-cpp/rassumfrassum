#!/usr/bin/env python
"""Server for location-shape: the request's line picks the case.

0: s1 a LocationLink[] to a.py, s2 a single Location to b.py, same
range; 1: s1 a Location to a.py, s2 a LocationLink to a.py with the
same selection range."""

import argparse

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()
S1 = args.name == 's1'
SEL = {'start': {'line': 3, 'character': 4}, 'end': {'line': 3, 'character': 7}}
FULL = {
    'start': {'line': 3, 'character': 0},
    'end': {'line': 5, 'character': 0},
}


def link(uri):
    return {'targetUri': uri, 'targetRange': FULL, 'targetSelectionRange': SEL}


def loc(uri):
    return {'uri': uri, 'range': SEL}


def answer(_id, params):
    line = params['position']['line']
    if line == 0:
        return [link('file:///a.py')] if S1 else loc('file:///b.py')
    return [loc('file:///a.py')] if S1 else [link('file:///a.py')]


run_toy_server(
    name=args.name,
    capabilities={'definitionProvider': True, 'referencesProvider': True},
    request_handlers={
        'textDocument/definition': answer,
        'textDocument/references': answer,
    },
)
