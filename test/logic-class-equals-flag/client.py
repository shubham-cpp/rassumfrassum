#!/usr/bin/env python
"""Client for logic-class-equals-flag test: hover's answer is the first argument."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    expected = sys.argv[1]
    client = await LspTestEndpoint.create()
    await client.initialize()
    req_id = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/dyn.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    resp = await client.read_response(req_id)
    assert resp.get('result', {}).get('contents') == expected, resp
    log('client', f'hover answered {expected!r}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
