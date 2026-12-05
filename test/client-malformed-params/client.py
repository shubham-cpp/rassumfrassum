#!/usr/bin/env python
"""A client message that makes a hook raise (didOpen without
textDocument) is dropped; the dispatcher goes on (SPEC-core-protocol
§8.4)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify('textDocument/didOpen', {})
    req = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/rass-malformed/a.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert 'result' in resp, resp
    log('client', 'ok')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
