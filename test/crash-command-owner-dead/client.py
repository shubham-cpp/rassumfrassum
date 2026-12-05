#!/usr/bin/env python
"""s2 owns x.fix and dies: executeCommand x.fix fails with -32803
naming s2 (SPEC-crash-isolation §2 #7)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/cmd.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify('textDocument/didSave', {'textDocument': {'uri': URI}})
    await asyncio.wait_for(
        client.read_notification('window/logMessage'), timeout=10
    )
    req = await client.request(
        'workspace/executeCommand', {'command': 'x.fix', 'arguments': []}
    )
    got = await asyncio.wait_for(client.read_response(req), timeout=10)
    err = got.get('error') or {}
    assert err.get('code') == -32803, got
    assert 's2' in err.get('message', ''), got
    log('client', f"x.fix: {err['message']}")
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
