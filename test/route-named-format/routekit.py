"""Shared pieces for the preset-routing scenarios: toy server entries
for scenario presets, and client helpers.  Import with
`sys.path.insert(0, <test>/route-named-format)`."""

import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')
URI = 'file:///tmp/route-scenario.py'
R0 = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 1}}
POS = {'textDocument': {'uri': URI}, 'position': R0['start']}
FMT = {
    'textDocument': {'uri': URI},
    'options': {'tabSize': 4, 'insertSpaces': True},
}


def toy(label, caps=None, *extra, kinds=None):
    """A dict entry for LABEL, recording to $ROUTE_REC/LABEL.jsonl."""
    cmd = [sys.executable, SERVER, '--name', label]
    cmd += ['--caps', json.dumps(caps or {})]
    if kinds is not None:
        cmd += ['--kinds', json.dumps(kinds)]
    if rec := os.environ.get('ROUTE_REC'):
        cmd += ['--record', os.path.join(rec, f'{label}.jsonl')]
    return {'name': label, 'cmd': [*cmd, *extra]}


def methods(label):
    """The methods LABEL received (from its --record file)."""
    path = os.path.join(os.environ['ROUTE_REC'], f'{label}.jsonl')
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding='utf-8') as f:
        for line in f:
            msg = json.loads(line)
            if msg.get('dir') == 'in' and 'method' in msg:
                out.append(msg['method'])
    return out


async def ask(client, method, params, *, error=False):
    """METHOD's result (or its error with ERROR)."""
    req_id = await client.request(method, params)
    resp = await asyncio.wait_for(client.read_response(req_id), 10)
    if error:
        assert 'error' in resp, resp
        return resp['error']
    assert 'error' not in resp, resp
    return resp['result']


async def open_doc(client, text='x\n'):
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': text}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
