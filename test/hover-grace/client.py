#!/usr/bin/env python
"""Hover grace: who is merged, and every reply well inside 3000 ms."""

import asyncio
import os
import time

from rassumfrassum.test2 import LspTestEndpoint, log

BOUND = int(os.environ['BOUND_MS']) / 1000
RULE = '\n\n---\n\n'


async def hover(client, line):
    params = {
        'textDocument': {'uri': 'file:///tmp/a.py'},
        'position': {'line': line, 'character': 0},
    }
    t0 = time.monotonic()
    resp = await client.read_response(
        await client.request('textDocument/hover', params)
    )
    took = time.monotonic() - t0
    assert took < BOUND, (line, took)
    return resp['result']['contents']['value']


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    # s2's early answer opens no grace: s1 is waited for
    assert await hover(client, 0) == f's1{RULE}s2'
    # s1 answered: s2 gets the grace, then is cancelled
    assert await hover(client, 1) == 's1'
    assert await hover(client, 2) == 's1'
    # s1's null opens no grace either
    assert await hover(client, 3) == 's2'
    log('client', 'hover grace respected')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
