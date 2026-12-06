#!/usr/bin/env python
"""Client for initialize-late-primary.  Case 'late': the primary s1
answers after the initialize timeout; rass waits for it, so the
initialize result carries s1, no Warning is shown and hover works.
Case 'deadline': s1 never answers; at the request deadline initialize
gets -32803 naming s1, and the client closes its end."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/rass-late-primary/a.py'
SCALE = float(os.environ.get('TIMEOUT_SCALE') or 1)
TIMEOUT = 10 * SCALE


async def late(client):
    resp = await asyncio.wait_for(client.initialize(), timeout=TIMEOUT)
    info = resp['result'].get('serverInfo', {})
    assert 's1' in info.get('name', ''), info
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': ''}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    req_id = await client.request('textDocument/hover', pos)
    # Any showMessage before the reply fails here
    hover = await asyncio.wait_for(client.read_response(req_id), TIMEOUT)
    assert hover.get('result'), hover
    await client.assert_no_message_pending(timeout_sec=0.5 * SCALE)
    log('client', f'initialize from {info.get("name")}; hover ok')
    await client.byebye()


async def deadline(client):
    req = await client.request(
        'initialize',
        {'processId': None, 'rootUri': None, 'capabilities': {}},
    )
    resp = await asyncio.wait_for(client.read_response(req), TIMEOUT)
    err = resp.get('error') or {}
    assert err.get('code') == -32803, resp
    assert err.get('message') == '[rass] no reply from s1', resp
    log('client', 'initialize got -32803 naming s1')
    client.writer.close()


async def main():
    client = await LspTestEndpoint.create()
    case = os.environ['RASS_TEST_CASE']
    await (late if case == 'late' else deadline)(client)


if __name__ == '__main__':
    asyncio.run(main())
