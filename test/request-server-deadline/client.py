#!/usr/bin/env python
"""A hook that awaits request_server or request_client inline blocks
the dispatcher only until the request deadline: it then sees
asyncio.TimeoutError, the other side gets $/cancelRequest, and later
requests are served."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

POS = {
    'textDocument': {'uri': 'file:///tmp/rass-deadline/a.py'},
    'position': {'line': 0, 'character': 0},
}


async def hover_answered(client):
    req = await client.request('textDocument/hover', POS)
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert 'result' in resp and resp['result'] is None, resp


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    # Case 1: request_server to a server that never answers
    await client.notify('test/askServer', {})
    note = await asyncio.wait_for(client.read_notification('test/result'), 30)
    assert note == {'which': 'test/askServer', 'outcome': 'timeout'}, note
    await hover_answered(client)
    log('client', 'case 1 ok')

    # Case 2: request_client, and the client never answers
    await client.notify('test/askClient', {})
    rass_id, _ = await asyncio.wait_for(client.read_request('custom/ask'), 30)
    cancel = await asyncio.wait_for(
        client.read_notification('$/cancelRequest'), 30
    )
    assert cancel == {'id': rass_id}, (cancel, rass_id)
    note = await asyncio.wait_for(client.read_notification('test/result'), 30)
    assert note == {'which': 'test/askClient', 'outcome': 'timeout'}, note
    await hover_answered(client)
    log('client', 'case 2 ok')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
