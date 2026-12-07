#!/usr/bin/env python
"""
Test client for late diagnostics scenario.
"""

from test2 import LspTestEndpoint, log, run_client


async def main():
    """Send a sequence of LSP messages."""

    client = await LspTestEndpoint.start()

    await client.did_open('file:///tmp/test.py', 'print("hello")\n')

    payload = await client.read_notification('textDocument/publishDiagnostics')
    diagnostics = payload.get('diagnostics', [])
    assert len(diagnostics) == 4, (
        f"Expected 4 diagnostics (2 from each server), got {len(diagnostics)}: {diagnostics}"
    )

    # Verify both servers contributed
    sources = {d.get('source') for d in diagnostics}
    assert 's1' in sources, (
        f"Expected diagnostics from s1, got sources: {sources}"
    )
    assert 's2' in sources, (
        f"Expected diagnostics from s2, got sources: {sources}"
    )

    log("client", "Got aggregated diagnostics from both servers")

    await client.byebye()


run_client(main)
