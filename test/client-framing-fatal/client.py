#!/usr/bin/env python
"""A frame without Content-Length can't be resynchronized: rass logs it
at error and ends the session as on EOF (SPEC-core-protocol §8.3)."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    client.writer.write(b'Content-Type: x\r\n\r\n{}')
    await client.writer.drain()
    await client.wait_eof(int(os.environ['BOUND_MS']) / 1000)
    log('client', 'EOF: ok')


if __name__ == '__main__':
    asyncio.run(main())
