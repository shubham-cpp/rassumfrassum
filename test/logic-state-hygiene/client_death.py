#!/usr/bin/env python
"""s1 and s2 publish for A; s2 dies on didSave.  The diagnostic data
rass kept for s2 goes with it (SPEC-crash-isolation §2 #6)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

A = 'file:///tmp/lsh/a.py'


async def stats(client):
    return (await client.read_response(await client.request('rass/stats')))[
        'result'
    ]


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': A, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    got = await client.read_notification('textDocument/publishDiagnostics')
    assert len(got['diagnostics']) == 2, got
    assert (await stats(client))['diag_index'] == 2
    await client.notify('textDocument/didSave', {'textDocument': {'uri': A}})
    got = await client.read_notification('textDocument/publishDiagnostics')
    assert len(got['diagnostics']) == 1, got
    left = await stats(client)
    assert left['diag_index'] == 1, left
    log('client', f'diagnostic lists after s2 died: {left["diag_index"]}')
    client.drain_inbox()
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
