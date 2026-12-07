#!/usr/bin/env python
"""A client request whose id looks like one of rass's own ("rass0") is
answered, even while rass's own pulls are in flight to the same server
(SPEC-core-protocol §4.4)."""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/rass-id/a.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x = 1\n')
    # rass now has pulls in flight to s1, which never answers them
    await asyncio.sleep(0.5)
    for n in range(4):
        req_id = f'rass{n}'
        await client.send_raw(
            {
                'jsonrpc': '2.0',
                'id': req_id,
                'method': 'textDocument/hover',
                'params': at(URI),
            }
        )
        resp = await asyncio.wait_for(client.read_response(req_id), 10)
        assert resp.get('result', {}).get('contents'), resp
    log('client', 'client ids rass0..rass3 all answered')
    await client.byebye()


run_client(main)
