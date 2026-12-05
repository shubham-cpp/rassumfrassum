#!/usr/bin/env python
"""After 'shutdown': a request gets -32600 and is not forwarded, a
didChange is dropped, and a cancel for a request still inflight is
still handled, with exactly one reply."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/rass-after-shutdown/a.py'
POS = {'textDocument': {'uri': URI}, 'position': {'line': 0, 'character': 0}}


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'languageId': 'python',
                'version': 1,
                'text': '',
            }
        },
    )
    # A slow definition, then shutdown, then its cancel
    definition = await client.request('textDocument/definition', POS)
    shutdown = await client.request('shutdown')
    await client.notify('$/cancelRequest', {'id': definition})

    resp = await asyncio.wait_for(client.read_response(definition), 10)
    assert resp.get('error', {}).get('code') == -32800, resp
    resp = await asyncio.wait_for(client.read_response(shutdown), 10)
    assert 'result' in resp and resp['result'] is None, resp
    log('client', 'definition cancelled after shutdown; shutdown answered')

    hover = await client.request('textDocument/hover', POS)
    resp = await asyncio.wait_for(client.read_response(hover), 10)
    err = resp.get('error') or {}
    assert err.get('code') == -32600, resp
    assert err.get('message') == '[rass] request after shutdown', resp
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': URI, 'version': 2},
            'contentChanges': [{'text': 'x'}],
        },
    )
    # Nothing else: no second reply to the definition, nothing for the
    # didChange
    await client.assert_no_message_pending(2.0)
    log('client', 'hover after shutdown got -32600')
    await client.notify('exit', {})
    sys.exit(0)


if __name__ == '__main__':
    asyncio.run(main())
