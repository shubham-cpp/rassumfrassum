#!/usr/bin/env python
"""
semanticTokens/* reach the owner fixed at initialize, whose legend is
advertised; no owner among the candidates gives null (SPEC-RA §3).
"""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

MODE = os.environ['MODE']
TD = 'textDocument/semanticTokens/'
RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 1, 'character': 0},
}


async def ask(client, method, name='a.py', **extra):
    params = {'textDocument': {'uri': f'file:///tmp/{name}'}, **extra}
    got = await client.read_response(await client.request(method, params))
    assert 'error' not in got, got
    return got['result']


async def who(client, method, name='a.py', **extra):
    got = await ask(client, method, name, **extra)
    return got['resultId']


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities'] if 'result' in init else init
    caps = caps.get('capabilities', caps)
    tokens = caps['semanticTokensProvider']
    owner = 's2' if MODE == 'nocap' else 's1'
    assert tokens['legend']['tokenTypes'] == [owner], tokens

    assert await who(client, TD + 'full') == owner
    assert await who(client, TD + 'full/delta', previousResultId='x') == owner
    assert await who(client, TD + 'range', range=RANGE) == owner
    if MODE == 'admits':
        assert await ask(client, TD + 'full', 'b.py') is None
    log('client', f'{MODE}: tokens owned by {owner}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
