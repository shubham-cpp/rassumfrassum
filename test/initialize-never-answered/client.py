#!/usr/bin/env python
"""A primary that never answers initialize: the client's initialize
gets -32803 naming s1 at the request deadline.  The client then just
closes its end."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log

BOUND_S = int(sys.argv[1]) / 1000


async def main():
    client = await LspTestEndpoint.create()
    req = await client.request(
        'initialize',
        {'processId': None, 'rootUri': None, 'capabilities': {}},
    )
    resp = await asyncio.wait_for(client.read_response(req), BOUND_S)
    err = resp.get('error') or {}
    assert err.get('code') == -32803, resp
    assert err.get('message') == '[rass] no reply from s1', resp
    log('client', 'initialize got -32803 naming s1')
    client.writer.close()


if __name__ == '__main__':
    asyncio.run(main())
