#!/usr/bin/env python
"""s1, the primary, crashes on hover: one Error showMessage naming
it, then EOF (SPEC-crash-isolation §4, §5)."""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/primary.py'
WANT = (
    '[rass] s1 (primary) stopped (exit code 3); '
    'rass is exiting so the editor can restart it.'
)


async def main():
    client = await LspTestEndpoint.start()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = at(URI)
    await client.request('textDocument/hover', pos)
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), 10
    )
    assert shown == {'type': 1, 'message': WANT}, shown
    client.drain_inbox()
    await client.wait_eof(10)
    log('client', 'Error shown, then EOF')


run_client(main)
