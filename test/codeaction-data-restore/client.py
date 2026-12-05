#!/usr/bin/env python
"""
codeAction context diagnostics, Kate shape (no data, code as a string,
no tags): each server gets its own diagnostics' data back and never the
other's; unmatched diagnostics pass unchanged; an empty context stays
empty.  Eglot shape (tokens echoed): the same, by token.
"""

import asyncio
import json

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/a.py'
NO = '-'


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def actions(client, diags):
    rng = {
        'start': {'line': 0, 'character': 0},
        'end': {'line': 2, 'character': 0},
    }
    got = await ask(
        client,
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': rng,
            'context': {'diagnostics': diags},
        },
    )
    seen = {}
    for a in got['result']:
        seen.update(json.loads(a['title']))
    return seen


def kate(d):
    out = {k: d[k] for k in ('range', 'severity', 'message', 'source')}
    if 'code' in d:
        out['code'] = str(d['code'])
    return out


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'languageId': 'python',
                'version': 1,
                'text': 'x = 1\ny\n',
            }
        },
    )
    diags = []
    while len(diags) < 3:
        note = await client.read_notification('textDocument/publishDiagnostics')
        diags = note['diagnostics']
    by = {(d['source'], d['message']): d for d in diags}
    a1, n1, a2 = (
        by['s1', 'unused x'],
        by['s1', 'no data'],
        by['s2tool', 'unused x'],
    )
    for d in diags:
        assert list(d['data']) == ['$rass'], d
    stray = {
        'range': {
            'start': {'line': 1, 'character': 0},
            'end': {'line': 1, 'character': 1},
        },
        'message': 'nobody said this',
    }

    seen = await actions(client, [kate(a1), kate(n1), kate(a2), stray])
    assert seen == {
        's1': [{'fix': 1}, NO, NO, NO],
        's2': [NO, NO, {'s2': 2}, NO],
    }, seen
    log('client', 'Kate shape: each server got its own data back')

    seen = await actions(client, [a1, n1, a2, stray])
    assert seen == {
        's1': [{'fix': 1}, NO, NO, NO],
        's2': [NO, NO, {'s2': 2}, NO],
    }, seen
    log('client', 'Eglot shape: tokens restored for their own server only')

    assert await actions(client, []) == {'s1': [], 's2': []}
    log('client', 'empty context stays empty')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
