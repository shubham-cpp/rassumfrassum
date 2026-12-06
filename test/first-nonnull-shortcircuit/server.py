#!/usr/bin/env python
"""Server for first-nonnull-shortcircuit: the request's line picks
the case.

0: s1 empty at once, s2 non-empty after $SLOW_MS; 1: s1 non-empty
after $SLOW_MS, s2 at once; 2: s1 at once, s2 never; 3, 4: both at
once (trigger cases); 5: s1 an error at once, s2 after $SLOW_MS."""

import argparse
import asyncio
import os

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()
NAME = args.name
S1 = NAME == 's1'
SLOW = int(os.environ['SLOW_MS']) / 1000


def range_on(line):
    return {
        'start': {'line': line, 'character': 0},
        'end': {'line': line, 'character': 1},
    }


def payload(method, line):
    sig = method == 'textDocument/signatureHelp'
    if line == 0 and S1:
        return {'signatures': []} if sig else None
    if sig:
        return {'signatures': [{'label': NAME}], 'activeSignature': 0}
    return [{'range': range_on(int(NAME[1:]))}]


def handler(method):
    def handle(msg_id, params, send):
        line = params['position']['line']
        if line == 2 and not S1:
            return  # never answers
        msg = {'jsonrpc': '2.0', 'id': msg_id, 'result': payload(method, line)}
        if line == 5 and S1:
            msg = {'jsonrpc': '2.0', 'id': msg_id}
            msg['error'] = {'code': -32603, 'message': 's1 failed'}
        slow = (line == 1) if S1 else (line in (0, 5))
        delay = SLOW if slow else 0
        asyncio.get_running_loop().call_later(delay, send, msg)

    return handle


run_toy_server(
    name=NAME,
    opts=args,
    capabilities={
        'documentHighlightProvider': True,
        'signatureHelpProvider': {'triggerCharacters': ['(']}
        if S1
        else {'triggerCharacters': ['('], 'retriggerCharacters': ['<']},
    },
    raw_request_handlers={
        m: handler(m)
        for m in (
            'textDocument/signatureHelp',
            'textDocument/documentHighlight',
        )
    },
)
