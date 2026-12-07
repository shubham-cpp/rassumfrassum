#!/usr/bin/env python
"""
completionItem/resolve with a 'data' rass did not stash (not an int)
is still answered.
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    for data in ([], {'a': 1}):
        req_id = await client.request(
            'completionItem/resolve', {'label': 'foo', 'data': data}
        )
        resp = await asyncio.wait_for(client.read_response(req_id), timeout=10)
        assert 'result' in resp or 'error' in resp, resp
        log('client', f'resolve with data={data!r} answered')
    await client.byebye()


run_client(main)
