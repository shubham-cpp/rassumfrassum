#!/usr/bin/env python3
"""
A client may reuse a request id once its request is answered.  rass
must aggregate the second request afresh, not treat its replies as
tardy replies to the first one.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

PARAMS = {
    'textDocument': {'uri': 'file:///test.py'},
    'position': {'line': 101, 'character': 5},
}


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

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


if __name__ == '__main__':
    asyncio.run(main())
