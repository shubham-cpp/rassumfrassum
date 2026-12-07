#!/usr/bin/env python
"""Client for server-env-cwd: just a session."""

from test2 import LspTestEndpoint, run_client


async def main():
    client = await LspTestEndpoint.start()
    await client.byebye()


run_client(main)
