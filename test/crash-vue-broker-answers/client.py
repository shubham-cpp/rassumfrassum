#!/usr/bin/env python
"""s2 (the TypeScript role) dies, or stays silent, while brokering a
tsserver/request: s1 still gets 'tsserver/response [[7, null]]'
within $WITHIN_MS, $ROUNDS times (SPEC-crash-isolation §2 #4)."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    within = int(os.environ['WITHIN_MS']) / 1000
    client = await LspTestEndpoint.create()
    await client.initialize()
    # Run 1's second round-trip starts after s2 is dead
    for _ in range(int(os.environ.get('ROUNDS', '1'))):
        req_id = await client.request('test/broker', {})
        await asyncio.wait_for(client.read_response(req_id), timeout=10)
        params = await asyncio.wait_for(
            client.read_notification('test/brokered'), timeout=within
        )
        assert params == [[7, None]], params
        log('client', 's1 got tsserver/response [[7, null]]')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
