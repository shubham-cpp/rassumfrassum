#!/usr/bin/env python
"""Client for server-env-cwd: just a session."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
