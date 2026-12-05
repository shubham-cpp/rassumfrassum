#!/usr/bin/env python
"""s2 never answers a fan-out definition: on the aggregation timeout
the client gets s1's result alone."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    uri = 'file:///tmp/rass-stragglers/a.py'
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': uri,
                'languageId': 'python',
                'version': 1,
                'text': 'x\nfoo\n',
            }
        },
    )
    req = await client.request(
        'textDocument/definition',
        {
            'textDocument': {'uri': uri},
            'position': {'line': 0, 'character': 0},
        },
    )
    resp = await asyncio.wait_for(client.read_response(req), timeout=20)
    result = resp.get('result')
    assert isinstance(result, list) and len(result) == 1, resp
    log('client', "got s1's result alone")
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
