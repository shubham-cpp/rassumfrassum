#!/usr/bin/env python
"""Server for hover-aggregation: the hover's line picks the case.

0: s1 (late) and s2 differ; 1: the same text; 2: both null; 3: both
error; 4: s1 null, s2 an odd payload; 5: plaintext and a MarkedString
pair."""

import argparse
import asyncio
import os

from rassumfrassum.test2 import run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()
NAME = args.name
DELAY = int(os.environ.get('DELAY_MS', '200')) / 1000
R = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 2}}


def answer(line):
    s1 = NAME == 's1'
    if line == 0:
        return {'contents': {'kind': 'markdown', 'value': f'**{NAME}**'}}
    if line == 1:
        if s1:
            return {
                'contents': {'kind': 'markdown', 'value': 'same'},
                'range': R,
            }
        return {'contents': 'same'}
    if line == 4:
        return None if s1 else {'contents': ['odd', ''], 'x-extra': 1}
    if line == 5:
        if s1:
            return {'contents': {'kind': 'plaintext', 'value': 'a*b'}}
        return {'contents': {'language': 'py', 'value': 'x: int'}, 'range': R}
    return None


def hover(msg_id, params, send):
    line = params['position']['line']
    if line == 3:
        msg = {'error': {'code': -32603, 'message': f'{NAME} failed'}}
    else:
        msg = {'result': answer(line)}
    msg.update(jsonrpc='2.0', id=msg_id)
    delay = DELAY if NAME == 's1' and line == 0 else 0
    asyncio.get_running_loop().call_later(delay, send, msg)


run_toy_server(
    name=NAME,
    capabilities={'hoverProvider': True},
    raw_request_handlers={'textDocument/hover': hover},
)
