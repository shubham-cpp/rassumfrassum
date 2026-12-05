#!/usr/bin/env python
"""
s2 answers hover with a bad frame: s1's hover still comes back, then
the Warning naming s2; a later hover works.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def hover(client, pos):
    req_id = await client.request('textDocument/hover', pos)
    resp = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    assert resp.get('result'), resp
    return resp['result']


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    # Only s1 can have answered it
    await hover(client, pos)
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    assert shown['type'] == 2, shown
    want = '[rass] s2 stopped (framing error: '
    assert shown['message'].startswith(want), shown
    await hover(client, pos)
    log('client', 'hover from s1, then the framing-error Warning')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
