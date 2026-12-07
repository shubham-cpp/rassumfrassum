#!/usr/bin/env python
"""Client for exit-reaps-grandchildren: the Kate ending (id-less
'shutdown', then 'exit'), then wait for rass to close our stdin."""

from test2 import LspTestEndpoint, run_client, scaled_timeout


async def main():
    client = await LspTestEndpoint.start()
    await client.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
    await client.send_raw({'jsonrpc': '2.0', 'method': 'exit'})
    await client.wait_eof(scaled_timeout(10))


run_client(main)
