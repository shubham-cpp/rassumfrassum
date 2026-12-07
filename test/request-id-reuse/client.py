#!/usr/bin/env python3
"""
A client may reuse a request id once its request is answered.  rass
must aggregate the second request afresh, not treat its replies as
tardy replies to the first one.
"""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client

PARAMS = at('file:///test.py', 101, 5)


async def main():
    client = await LspTestEndpoint.start()

    for attempt in (1, 2, 3):
        await client.send_raw(
            {
                'jsonrpc': '2.0',
                'id': 7,
                'method': 'textDocument/definition',
                'params': PARAMS,
            }
        )
        response = await asyncio.wait_for(client.read_response(7), timeout=5)
        # Location[] without linkSupport (SPEC-RA §3): read either shape
        uris = sorted(
            d.get('targetUri', d.get('uri')) for d in response['result']
        )
        log('client', f'attempt {attempt}: {uris}')
        assert uris == ['file:///s1.py', 'file:///s2.py'], uris

    await client.byebye()


run_client(main)
