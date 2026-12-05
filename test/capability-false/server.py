#!/usr/bin/env python
"""Server for capability-false test.

s1 advertises renameProvider and definitionProvider as false; its
handlers exit the process, so a misrouted request kills it.
"""

import argparse
import os

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()

URI = 'file:///tmp/capfalse.py'


def handle_rename(msg_id, params):
    if args.name == 's1':
        os._exit(3)
    return {'changes': {URI: [{'range': _range(), 'newText': 'y'}]}}


def handle_definition(msg_id, params):
    if args.name == 's1':
        os._exit(3)
    return [{'uri': URI, 'range': _range()}]


def handle_code_action(msg_id, params):
    return [{'title': f'action from {args.name}'}]


def _range():
    return {
        'start': {'line': 0, 'character': 0},
        'end': {'line': 0, 'character': 1},
    }


if args.name == 's1':
    caps = {'renameProvider': False, 'definitionProvider': False}
else:
    caps = {
        'renameProvider': True,
        'definitionProvider': True,
        'codeActionProvider': {},
    }

run_toy_server(
    name=args.name,
    capabilities=caps,
    request_handlers={
        'textDocument/rename': handle_rename,
        'textDocument/definition': handle_definition,
        'textDocument/codeAction': handle_code_action,
    },
)
