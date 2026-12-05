#!/usr/bin/env python
"""
s2 crashes on didChange: the session goes on with s1 (SPEC-CI §1, §2).
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': URI, 'version': 2},
            'contentChanges': [{'text': 'y\n'}],
        },
    )
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    hover = await ask(client, 'textDocument/hover', pos)
    assert hover.get('result'), hover
    rng = {'start': pos['position'], 'end': pos['position']}
    acts = await ask(
        client,
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': rng,
            'context': {'diagnostics': []},
        },
    )
    titles = [a['title'] for a in acts['result']]
    assert titles == ['s1 fix'], titles
    log('client', 'hover and codeAction answered from s1')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
