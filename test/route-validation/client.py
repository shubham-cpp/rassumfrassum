#!/usr/bin/env python
"""The session starts: initialize, then shutdown and exit."""

from test2 import LspTestEndpoint, run_client


async def main():
    client = await LspTestEndpoint.start()
    await client.byebye()


run_client(main)
