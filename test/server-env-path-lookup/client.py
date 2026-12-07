#!/usr/bin/env python
"""Client for server-env-path-lookup: just a session."""

from test2 import LspTestEndpoint, run_client


async def main():
    client = await LspTestEndpoint.start()
    await client.byebye()


run_client(main)
