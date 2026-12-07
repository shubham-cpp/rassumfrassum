#!/usr/bin/env python
"""A client session that only starts and ends: initialize (answered
within 10 s), then shutdown and exit."""

import asyncio

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.create()
    await asyncio.wait_for(client.initialize(), timeout=10)
    log('client', 'initialize answered')
    await client.byebye()


run_client(main)
