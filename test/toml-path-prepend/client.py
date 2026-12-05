#!/usr/bin/env python
"""Initialize and shut down: the server launched."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    assert init['result']['serverInfo']['name'] == 's1', init
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
