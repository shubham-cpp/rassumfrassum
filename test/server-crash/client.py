#!/usr/bin/env python
"""
s2 crashes after initialized; hover is still answered, by s1.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    # Let s2's crash land before asking
    await asyncio.sleep(0.5)
    req_id = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/x.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    hover = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    assert hover.get('result'), hover
    log('client', 'hover answered after s2 crashed')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
