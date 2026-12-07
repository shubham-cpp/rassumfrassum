#!/usr/bin/env python
"""
Simple test client for real LSP servers.
"""

from test2 import LspTestEndpoint, run_client


async def main():
    """Send initialize and shutdown to real servers."""

    client = await LspTestEndpoint.create()

    # Initialize
    init_response = await client.initialize()

    # Just verify we got a response with capabilities
    result = init_response.get('result', {})
    capabilities = result.get('capabilities', {})
    assert capabilities, "Expected capabilities in initialize response"

    # Shutdown
    await client.byebye()


run_client(main)
