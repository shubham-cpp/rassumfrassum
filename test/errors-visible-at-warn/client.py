#!/usr/bin/env python
"""Client for errors-visible-at-warn test: expects rass to go away."""

import asyncio

from rassumfrassum.json import read_message
from rassumfrassum.test2 import LspTestEndpoint, log


async def until_eof(client: LspTestEndpoint) -> None:
    while await read_message(client.reader) is not None:
        pass


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await asyncio.wait_for(until_eof(client), timeout=10)
    log('client', 'Got EOF')


if __name__ == '__main__':
    asyncio.run(main())
