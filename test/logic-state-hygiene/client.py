#!/usr/bin/env python
"""--stream-diagnostics: s1 streams for A, the client closes A and s1
clears it.  Nothing is left to clear for A should s1 die."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

A = 'file:///tmp/lsh/a.py'


async def stats(client):
    return (await client.read_response(await client.request('rass/stats')))[
        'result'
    ]


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize(
        capabilities={'textDocument': {'$streamingDiagnostics': True}}
    )
    doc = {'uri': A, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    got = await client.read_notification('$/streamDiagnostics')
    assert got['diagnostics'], got
    assert (await stats(client))['streamed'] == 1
    await client.notify('textDocument/didClose', {'textDocument': {'uri': A}})
    await client.notify('test/publishRaw', {'uris': [A], 'clear': True})
    got = await client.read_notification('$/streamDiagnostics')
    assert got['diagnostics'] == [], got
    left = await stats(client)
    assert left['streamed'] == 0, left
    log('client', f'streamed after close: {left["streamed"]}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
