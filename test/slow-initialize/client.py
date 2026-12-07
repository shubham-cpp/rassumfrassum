#!/usr/bin/env python
"""
Test that rass waits for a server that is slow to answer initialize.

s2 takes longer than the usual 3000ms aggregation timeout, but within
the initialize timeout, so the client must see its capabilities and get
requests routed to it.
"""

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.create()
    response = await client.initialize()
    caps = response['result']['capabilities']
    assert caps.get('definitionProvider'), f"Expected s2's capabilities: {caps}"

    # Only s2 provides definitions
    response = await client.ask(
        'textDocument/definition', at('file:///tmp/test.py')
    )
    log("client", f"Got definition response: {response}")
    result = response.get('result')
    assert result and result[0]['uri'] == 'file:///tmp/s2.py', (
        f"Expected s2's definition, got {response}"
    )

    await client.byebye()


run_client(main)
