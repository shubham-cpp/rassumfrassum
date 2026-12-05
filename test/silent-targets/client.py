#!/usr/bin/env python
"""Requests to servers that never answer end at the request deadline:
null for hover and definition, -32803 for rename."""

import asyncio
import sys
import time

from rassumfrassum.test2 import LspTestEndpoint, log

BOUND_S = int(sys.argv[1]) / 1000


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    uri = 'file:///tmp/rass-silent/a.py'
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': uri,
                'languageId': 'python',
                'version': 1,
                'text': 'x = 1\n',
            }
        },
    )
    pos = {
        'textDocument': {'uri': uri},
        'position': {'line': 0, 'character': 0},
    }
    start = time.monotonic()
    hover = await client.request('textDocument/hover', pos)
    definition = await client.request('textDocument/definition', pos)
    rename = await client.request(
        'textDocument/rename', {**pos, 'newName': 'y'}
    )

    async def read(req):
        left = BOUND_S - (time.monotonic() - start)
        return await asyncio.wait_for(client.read_response(req), left)

    for req in (hover, definition):
        resp = await read(req)
        assert 'result' in resp and resp['result'] is None, resp
    resp = await read(rename)
    err = resp.get('error') or {}
    assert err.get('code') == -32803, resp
    assert err.get('message') == '[rass] no reply from s1', resp
    log('client', 'all three answered at the deadline')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
