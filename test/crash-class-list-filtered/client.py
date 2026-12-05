#!/usr/bin/env python
"""Hover gets both servers' parts; after s2 dies on didSave, s1's
alone, answered at once."""

import asyncio
import json

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/classlist.py'
POS = {'textDocument': {'uri': URI}, 'position': {'line': 0, 'character': 0}}


async def hover(client):
    req_id = await client.request('textDocument/hover', POS)
    resp = await asyncio.wait_for(client.read_response(req_id), 5)
    assert 'error' not in resp, resp
    return json.dumps(resp['result'])


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    both = await hover(client)
    assert 's1' in both and 's2' in both, both
    await client.notify('textDocument/didSave', {'textDocument': {'uri': URI}})
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), 10
    )
    assert 'stopped' in shown['message'], shown
    alone = await hover(client)
    assert 's1' in alone and 's2' not in alone, alone
    log('client', f'after s2 died: {alone}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
