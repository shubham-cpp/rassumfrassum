#!/usr/bin/env python
"""s1, the primary, crashes on hover: one Error showMessage naming
it, then EOF (SPEC-crash-isolation §4, §5)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/primary.py'
WANT = (
    '[rass] s1 (primary) stopped (exit code 3); '
    'rass is exiting so the editor can restart it.'
)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    await client.request('textDocument/hover', pos)
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), 10
    )
    assert shown == {'type': 1, 'message': WANT}, shown
    client.drain_inbox()
    await client.wait_eof(10)
    log('client', 'Error shown, then EOF')


if __name__ == '__main__':
    asyncio.run(main())
