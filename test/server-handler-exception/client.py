#!/usr/bin/env python
"""A logic hook that raises while rass handles a server message never
stops that server's reader: the message is dropped, a reply's client
request gets -32603 at once, and later requests are answered."""

import asyncio
import os
import time

from rassumfrassum.test2 import LspTestEndpoint, log

POS = {
    'textDocument': {'uri': 'file:///tmp/rass-boom/a.py'},
    'position': {'line': 0, 'character': 0},
}
REPLY_S = int(os.environ['REPLY_MS']) / 1000


async def hover_answered(client):
    req = await client.request('textDocument/hover', POS)
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert resp.get('result', {}).get('contents'), resp


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    # Notification case: s1 sends 'boom', the hook raises
    await client.notify('test/sendBoom', {})
    await hover_answered(client)
    log('client', 'notification case ok')

    # A non-object message from s1 is dropped; s1 still answers
    await client.notify('test/sendJunk', {})
    await hover_answered(client)
    log('client', 'junk case ok')

    # A body that isn't JSON is dropped; s1 still answers
    await client.notify('test/sendBadJson', {})
    await hover_answered(client)
    log('client', 'bad JSON case ok')

    # Response case (E-24): the hook raises on s1's definition reply
    t0 = time.monotonic()
    req = await client.request('textDocument/definition', POS)
    resp = await asyncio.wait_for(client.read_response(req), 30)
    took = time.monotonic() - t0
    assert resp.get('error', {}).get('code') == -32603, resp
    assert took < REPLY_S, f'-32603 took {took:.2f}s'
    await hover_answered(client)
    log('client', f'response case ok ({took:.2f}s)')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
