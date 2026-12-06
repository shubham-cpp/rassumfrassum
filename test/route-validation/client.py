#!/usr/bin/env python
"""The session starts: initialize, then shutdown and exit."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
