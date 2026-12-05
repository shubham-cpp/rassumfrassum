#!/usr/bin/env python
"""
Initialize, then shut down (server-stderr-modes).
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await asyncio.wait_for(client.initialize(), timeout=10)
    log('client', 'initialize answered')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
