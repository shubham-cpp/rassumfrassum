#!/usr/bin/env python
"""A resolve its owner cannot do, or answers null, echoes the item."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 0, 'character': 1},
}


async def ask(client, method, params):
    msg = await client.read_response(await client.request(method, params))
    assert 'error' not in msg, msg
    return msg['result']


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    # codeLens is s1's, which cannot resolve: the lens comes back
    lens = {'range': RANGE, 'data': 7}
    got = await ask(client, 'codeLens/resolve', lens)
    assert got == lens, got

    # documentLink is s1's, which resolves
    link = {'range': RANGE, 'data': 'x'}
    got = await ask(client, 'documentLink/resolve', link)
    assert got == {**link, 'by': 's1'}, got
    # ... or answers null: the link comes back
    link = {'range': RANGE, 'data': 'nowhere'}
    got = await ask(client, 'documentLink/resolve', link)
    assert got == link, got

    log('client', 'unresolvable items come back as sent')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
