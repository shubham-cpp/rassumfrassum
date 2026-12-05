#!/usr/bin/env python
"""A body that isn't JSON gets -32700 with id null (§8.1); invalid
client messages get -32600 with id null; an id-null response gets
nothing.  Each is followed by a hover that succeeds
(SPEC-core-protocol §8.2)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

HOVER = {
    'textDocument': {'uri': 'file:///tmp/rass-parse/a.py'},
    'position': {'line': 0, 'character': 0},
}


async def hover_ok(client):
    req = await client.request('textDocument/hover', HOVER)
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert 'result' in resp, resp


async def invalid(client, obj):
    await client.send_raw(obj)
    msg = await asyncio.wait_for(client.read_message(), 30)
    assert msg.get('id', 'absent') is None, (obj, msg)
    assert msg.get('error', {}).get('code') == -32600, (obj, msg)
    await hover_ok(client)
    log('client', f'{obj!r}: -32600 ok')


async def parse_error(client, body):
    await client.send_frame(body)
    msg = await asyncio.wait_for(client.read_message(), 30)
    assert msg.get('id', 'absent') is None, (body, msg)
    assert msg.get('error', {}).get('code') == -32700, (body, msg)
    await hover_ok(client)
    log('client', f'{body!r}: -32700 ok')


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await parse_error(client, b'{bad')
    await parse_error(client, b'"\xff\xfe"')  # not UTF-8
    await invalid(client, [1])
    await invalid(client, {'jsonrpc': '2.0'})
    await invalid(
        client, {'jsonrpc': '2.0', 'id': [1], 'method': 'textDocument/hover'}
    )
    await client.send_raw(
        {'jsonrpc': '2.0', 'id': None, 'error': {'code': -1, 'message': 'x'}}
    )
    await client.assert_no_message_pending(timeout_sec=0.5)
    await hover_ok(client)
    log('client', 'ok')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
