#!/usr/bin/env python
"""Requests to servers that never answer end at the request deadline:
EMPTY[method] for hover and definition (null) and references ([]),
-32803 for rename."""

import asyncio
import sys
import time

from test2 import LspTestEndpoint, at, log, run_client

BOUND_S = int(sys.argv[1]) / 1000


async def main():
    client = await LspTestEndpoint.start()
    uri = 'file:///tmp/rass-silent/a.py'
    await client.did_open(uri, 'x = 1\n')
    pos = at(uri)
    start = time.monotonic()
    hover = await client.request('textDocument/hover', pos)
    definition = await client.request('textDocument/definition', pos)
    refs = await client.request(
        'textDocument/references',
        {**pos, 'context': {'includeDeclaration': True}},
    )
    rename = await client.request(
        'textDocument/rename', {**pos, 'newName': 'y'}
    )

    async def read(req):
        left = BOUND_S - (time.monotonic() - start)
        return await asyncio.wait_for(client.read_response(req), left)

    for req in (hover, definition):
        resp = await read(req)
        assert 'result' in resp and resp['result'] is None, resp
    resp = await read(refs)
    assert resp.get('result') == [], resp
    resp = await read(rename)
    err = resp.get('error') or {}
    assert err.get('code') == -32803, resp
    assert err.get('message') == '[rass] no reply from s1', resp
    log('client', 'all four answered at the deadline')
    await client.byebye()


run_client(main)
