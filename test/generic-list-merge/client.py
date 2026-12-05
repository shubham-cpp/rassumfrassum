#!/usr/bin/env python
"""
Responses that are lists, from a request rass sends to several
servers, are concatenated by the generic merge.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    req_id = await client.request('workspace/symbol', {'query': ''})
    result = (await client.read_response(req_id))['result']
    names = {s['name'] for s in result}
    assert names == {'alpha', 'beta'}, result
    log('client', f'got symbols {sorted(names)}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
