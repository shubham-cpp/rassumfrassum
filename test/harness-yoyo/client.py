#!/usr/bin/env python
"""
Harness self-test for yoyo.py: after rass has exited, the client still
writes 1 MiB, and yoyo must keep reading it rather than leave the
client blocked on a full pipe.
"""

import asyncio
import sys

from rassumfrassum.json import read_message
from rassumfrassum.test2 import LspTestEndpoint, log, scaled_timeout


async def until_eof(client: LspTestEndpoint) -> None:
    while await read_message(client.reader) is not None:
        pass


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await asyncio.wait_for(until_eof(client), scaled_timeout(10))
    log('client', 'rass is gone; writing 1 MiB anyway')
    filler = {'text': 'x' * 1024}
    for _ in range(1024):
        await client.notify('custom/filler', filler)
    log('client', 'all written')
    sys.exit(0)


if __name__ == '__main__':
    asyncio.run(main())
