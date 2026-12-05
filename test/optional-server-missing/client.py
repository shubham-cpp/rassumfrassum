#!/usr/bin/env python
"""Client for optional-server-missing: hover reaches the primary."""

import asyncio
import json

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    req_id = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/opt.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    resp = await client.read_response(req_id)
    assert 's1' in json.dumps(resp.get('result')), resp
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
