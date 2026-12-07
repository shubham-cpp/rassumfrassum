#!/usr/bin/env python
"""
A completionItem/resolve that rass answers itself (a DirectResponse: s1
cannot resolve, so rass echoes the item), followed in the same write by
its cancel, gets exactly one reply.  The dispatcher handles messages in order and a DirectResponse
is always answered (SPEC-core-protocol §3), so that reply is the
result; the late cancel is ignored.  rass does not crash on it, and
keeps serving.
"""

import asyncio
import json

from test2 import LspTestEndpoint, at, log, run_client


def frame(obj) -> bytes:
    body = json.dumps(obj).encode()
    return f'Content-Length: {len(body)}\r\n\r\n'.encode() + body


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open('file:///a.py')
    doc = at('file:///a.py')
    item = (await client.ask('textDocument/completion', doc))['result'][
        'items'
    ][0]
    assert item.get('data') == {'$rass': 1}, item  # rass wrapped it

    # The resolve and its cancel arrive in one write.
    resolve = {
        'jsonrpc': '2.0',
        'id': 500,
        'method': 'completionItem/resolve',
        'params': item,
    }
    cancel = {
        'jsonrpc': '2.0',
        'method': '$/cancelRequest',
        'params': {'id': 500},
    }
    client.writer.write(frame(resolve) + frame(cancel))
    await client.writer.drain()

    resp = await asyncio.wait_for(client.read_response(500), timeout=5)
    assert resp.get('result', {}).get('detail') == 'from s1', resp
    log('client', 'resolve answered once; late cancel ignored')
    await client.assert_no_message_pending(1.0)

    # rass still serves: an uncancelled resolve is echoed
    req = await client.request('completionItem/resolve', item)
    resp = await asyncio.wait_for(client.read_response(req), timeout=5)
    assert resp.get('result', {}).get('detail') == 'from s1', resp
    log('client', 'second resolve echoed')
    await client.byebye()


run_client(main)
