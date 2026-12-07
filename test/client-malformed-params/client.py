#!/usr/bin/env python
"""A client message that makes a hook raise (didOpen without
textDocument) is dropped; the dispatcher goes on (SPEC-core-protocol
§8.4)."""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    await client.notify('textDocument/didOpen', {})
    req = await client.request(
        'textDocument/hover',
        at('file:///tmp/rass-malformed/a.py'),
    )
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert 'result' in resp, resp
    log('client', 'ok')
    await client.byebye()


run_client(main)
