#!/usr/bin/env python
"""Client for errors-visible-at-warn test: expects rass to go away."""

import asyncio

from test2 import LspTestEndpoint, log, run_client

from rassumfrassum.json import read_message


async def until_eof(client: LspTestEndpoint) -> None:
    while await read_message(client.reader) is not None:
        pass


async def main():
    client = await LspTestEndpoint.start()
    await asyncio.wait_for(until_eof(client), timeout=10)
    log('client', 'Got EOF')


run_client(main)
