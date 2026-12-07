#!/usr/bin/env python
"""
With --quiet-server, rass still drains the server's stderr, so a
server that writes a lot of it does not block.
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.create()
    await asyncio.wait_for(client.initialize(), timeout=10)
    log('client', 'initialize answered')
    await client.byebye()


run_client(main)
