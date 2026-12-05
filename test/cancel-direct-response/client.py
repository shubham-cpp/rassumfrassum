#!/usr/bin/env python
"""
A completionItem/resolve that rass answers itself (a DirectResponse from
its stash), followed in the same write by its cancel, gets exactly one
reply.  The dispatcher handles messages in order and a DirectResponse
is always answered (SPEC-core-protocol §3), so that reply is the
result; the late cancel is ignored.  rass does not crash on it, and
keeps serving.
"""

import asyncio
import json

from rassumfrassum.test2 import LspTestEndpoint, log


def frame(obj) -> bytes:
    body = json.dumps(obj).encode()
    return f'Content-Length: {len(body)}\r\n\r\n'.encode() + body


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': 'file:///a.py',
                'languageId': 'python',
                'version': 1,
                'text': '',
            }
        },
    )
    doc = {
        'textDocument': {'uri': 'file:///a.py'},
        'position': {'line': 0, 'character': 0},
    }
    req = await client.request('textDocument/completion', doc)
    item = (await client.read_response(req))['result']['items'][0]
    assert isinstance(item.get('data'), int), item  # rass stashed it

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

    # rass still serves: an uncancelled resolve is answered from the stash
    req = await client.request('completionItem/resolve', item)
    resp = await asyncio.wait_for(client.read_response(req), timeout=5)
    assert resp.get('result', {}).get('detail') == 'from s1', resp
    log('client', 'second resolve answered from the stash')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
