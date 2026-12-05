#!/usr/bin/env python
"""
completionItem/resolve with a 'data' rass did not stash (not an int)
is still answered.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    for data in ([], {'a': 1}):
        req_id = await client.request(
            'completionItem/resolve', {'label': 'foo', 'data': data}
        )
        resp = await asyncio.wait_for(client.read_response(req_id), timeout=10)
        assert 'result' in resp or 'error' in resp, resp
        log('client', f'resolve with data={data!r} answered')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
