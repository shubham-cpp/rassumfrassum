#!/usr/bin/env python
"""Server for cancel-direct-response: completion items without 'data'."""

from rassumfrassum.test2 import run_toy_server


def handle_completion(msg_id, params):
    return {
        'isIncomplete': False,
        'items': [{'label': 'foo', 'detail': 'from s1'}],
    }


run_toy_server(
    name='s1',
    capabilities={'completionProvider': {'resolveProvider': True}},
    request_handlers={'textDocument/completion': handle_completion},
)
