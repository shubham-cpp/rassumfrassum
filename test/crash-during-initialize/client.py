#!/usr/bin/env python
"""
s2 crashes on initialize, or at launch ($QUIET_MS set): then nothing
reaches the client during QUIET_MS before it sends initialize.
"""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.create()
    if quiet_ms := int(os.environ.get('QUIET_MS', '0')):
        try:
            early = await client.read_message(timeout_sec=quiet_ms / 1000)
        except asyncio.TimeoutError:
            pass
        else:
            raise AssertionError(f'message before initialize: {early}')
    init = await asyncio.wait_for(client.initialize(), timeout=10)
    info = init['result']['serverInfo']
    assert info['name'] == 's1', info
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    assert shown['type'] == 2, shown
    want = f'[rass] s2 stopped (exit code {os.environ["WANT_RC"]})'
    assert shown['message'].startswith(want), shown
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    req_id = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': URI},
            'position': {'line': 0, 'character': 0},
        },
    )
    hover = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    assert hover.get('result'), hover
    log('client', 'initialize and hover from s1 alone')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
