#!/usr/bin/env python
"""
A stderr line longer than the asyncio reader limit does not stop rass
forwarding (and draining) the rest of the server's stderr.
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.create()
    await asyncio.wait_for(client.initialize(), timeout=10)
    log('client', 'initialize answered')
    await client.byebye()


run_client(main)
