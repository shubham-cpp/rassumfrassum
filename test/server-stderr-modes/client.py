#!/usr/bin/env python
"""
Initialize, then shut down (server-stderr-modes).
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.create()
    await asyncio.wait_for(client.initialize(), timeout=10)
    log('client', 'initialize answered')
    await client.byebye()


run_client(main)
