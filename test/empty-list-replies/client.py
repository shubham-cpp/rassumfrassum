#!/usr/bin/env python
"""documentColor and colorPresentation: [] for no answer, never null."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

DOC = {'textDocument': {'uri': 'file:///tmp/a.py'}}
RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 0, 'character': 1},
}
COLOR = {'red': 1, 'green': 0, 'blue': 0, 'alpha': 1}


async def ask(client, method, params):
    msg = await client.read_response(await client.request(method, params))
    assert 'error' not in msg, msg
    return msg['result']


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    got = await ask(client, 'textDocument/documentColor', DOC)
    assert got == [], got
    got = await ask(
        client,
        'textDocument/colorPresentation',
        {**DOC, 'color': COLOR, 'range': RANGE},
    )
    assert got == [], got
    log('client', 'empty color replies are []')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
