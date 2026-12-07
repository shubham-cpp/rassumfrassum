#!/usr/bin/env python
"""
A more complete test client that exercises various LSP messages.
"""

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    """Send a sequence of LSP messages."""

    client = await LspTestEndpoint.create()
    init_response = await client.initialize()

    # Verify merged serverInfo
    result = init_response['result']
    assert 'serverInfo' in result, f"Expected 'serverInfo' in result: {result}"
    server_info = result['serverInfo']
    # Primary server should always come first
    assert server_info.get('name') == 's1+s2', (
        f"Expected merged name 's1+s2', got '{server_info.get('name')}'"
    )
    log("client", f"Verified merged server name: {server_info['name']}")

    await client.did_open('file:///tmp/test.py', 'print("hello")\n')

    payload = await client.read_notification('textDocument/publishDiagnostics')
    log("client", f"Got diagnostics {payload}")

    # Hover request

    hover_response = await client.ask(
        'textDocument/hover', at('file:///tmp/test.py')
    )
    assert 'result' in hover_response or 'error' in hover_response, (
        f"Expected 'result' or 'error' in hover response: {hover_response}"
    )
    log("client", f"Got hover response {hover_response}")

    await client.byebye()


run_client(main)
