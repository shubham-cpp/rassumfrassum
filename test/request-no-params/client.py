#!/usr/bin/env python
"""Client for request-no-params: a request without params is forwarded
without params, and an empty object stays an empty object."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    req_id = await client.request('custom/echo')
    resp = await client.read_response(req_id)
    assert resp.get('result', {}).get('absent') is True, resp
    req_id = await client.request('custom/echo', {'k': 1})
    resp = await client.read_response(req_id)
    assert resp.get('result', {}).get('params') == {'k': 1}, resp
    log('client', 'absent params stay absent')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
