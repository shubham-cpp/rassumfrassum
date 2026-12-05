#!/usr/bin/env python
"""
20 fanned hovers ending every way an aggregation can (SPEC-RA §10):
afterwards rass holds no aggregation state.
"""

import asyncio
import time

from rassumfrassum.test2 import LspTestEndpoint, log


def hover_at(line):
    return {
        'textDocument': {'uri': 'file:///tmp/a.py'},
        'position': {'line': line, 'character': 0},
    }


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    # A live aggregation is counted
    live = await client.request('textDocument/hover', hover_at(4))
    stats = await client.read_response(await client.request('rass/stats'))
    assert stats['result']['aggregations'] == 1, stats
    await client.notify('$/cancelRequest', {'id': live})
    await client.read_response(live)

    for i in range(20):
        line = i % 6
        req = await client.request('textDocument/hover', hover_at(line))
        t0 = time.monotonic()
        if line == 4:
            await asyncio.sleep(0.05)
            await client.notify('$/cancelRequest', {'id': req})
        got = await client.read_response(req)
        if line == 4:
            assert got.get('error', {}).get('code') == -32800, got
        else:
            # The answer is s1's alone; s2's comes too late for it
            want = {0: 's1', 1: 's1', 2: 'early', 3: 'grace', 5: 'long'}[line]
            assert got['result']['contents']['value'] == want, got
        took = time.monotonic() - t0
        if line in (2, 3):
            # ready() answered long before the 1 s aggregation timeout
            assert took < 0.6, (line, took)
        elif line == 1:
            assert took >= 0.9, (line, took)
        elif line == 5:
            # still the 1 s timeout, not s2's reply at 1.5 s
            assert 0.9 <= took < 1.4, (line, took)
    # Stragglers' late replies arrive and are dropped
    await asyncio.sleep(2.0)
    stats = await client.read_response(await client.request('rass/stats'))
    assert stats['result']['aggregations'] == 0, stats
    log('client', f"aggregations={stats['result']['aggregations']}")
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
