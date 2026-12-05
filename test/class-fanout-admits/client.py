#!/usr/bin/env python
"""
A logic class's own server list passes admits() before dispatch
(SPEC-RA §1, F-14); with nothing left the reply is EMPTY[method].
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def ask(client, method, params):
    return await client.read_response(await client.request(method, params))


def hover(name, line=0):
    return {
        'textDocument': {'uri': f'file:///tmp/{name}'},
        'position': {'line': line, 'character': 0},
    }


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    got = await ask(client, 'textDocument/hover', hover('a.py'))
    merged = 's1 hover\n\n---\n\ns2 hover'
    assert got['result']['contents']['value'] == merged, got
    got = await ask(client, 'textDocument/hover', hover('b.py'))
    assert got['result']['contents'] == 's1 hover', got
    # The class picks only s2, which admits refuses: EMPTY, no error
    got = await ask(client, 'textDocument/hover', hover('b.py', 9))
    assert 'error' not in got and got['result'] is None, got

    got = await ask(client, 'x/seen', {'who': 's1'})
    assert got['result'] == ['a.py', 'b.py'], got
    got = await ask(client, 'x/seen', {'who': 's2'})
    assert got['result'] == ['a.py'], got
    log('client', 'class-made lists pass admits')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
