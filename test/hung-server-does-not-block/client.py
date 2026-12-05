#!/usr/bin/env python
"""Client for hung-server-does-not-block: s2 stopped reading its stdin;
1 MiB of didChange must not stop s1 from answering hover."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/rass-hung/a.py'
CHUNK = 'x' * (16 * 1024)
TOTAL = 1024 * 1024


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
                'text': '',
            }
        },
    )
    for v in range(2, 2 + TOTAL // len(CHUNK)):
        await client.notify(
            'textDocument/didChange',
            {
                'textDocument': {'uri': URI, 'version': v},
                'contentChanges': [{'text': CHUNK}],
            },
        )
    req = await client.request(
        'textDocument/hover',
        {'textDocument': {'uri': URI}, 'position': {'line': 0, 'character': 0}},
    )
    resp = await client.read_response(req)
    assert resp.get('result'), f'no hover from s1: {resp}'
    log('client', 'hover answered while s2 is hung')
    req = await client.request('shutdown')
    resp = await client.read_response(req)
    assert 'result' in resp and resp['result'] is None, resp
    await client.notify('exit', {})


if __name__ == '__main__':
    asyncio.run(main())
