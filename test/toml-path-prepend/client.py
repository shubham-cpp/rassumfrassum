#!/usr/bin/env python
"""Initialize and shut down: the server launched."""

from test2 import LspTestEndpoint, run_client


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    assert init['result']['serverInfo']['name'] == 's1', init
    await client.byebye()


run_client(main)
