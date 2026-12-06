#!/usr/bin/env python
"""HOOK=drop: the client sees only the real diagnostics.  HOOK=raise:
it sees everything, as one list per publish, and rass stays up."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import R0, ask, change, finish, next_publish, open_doc, shutdown, uri

from rassumfrassum.test2 import LspTestEndpoint

A = uri('a.py')
RAISE = os.environ['HOOK'] == 'raise'
WANT = (
    [('s1', 'X'), ('s1', 'Y'), ('s2', 'X'), ('s2', 'Y')]
    if RAISE
    else [('s1', 'X'), ('s2', 'X')]
)


def seen(p):
    return sorted((d['source'], d['code']) for d in p['diagnostics'])


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    for v in (1, 2):
        if v == 2:
            await change(client, 'a.py', 2)
        # one aggregated list holding both servers' diagnostics
        p, _ = await next_publish(
            client, A, lambda p, v=v: p.get('version') == v
        )
        assert seen(p) == WANT, seen(p)
    stats = await ask(client, 'rass/stats', {})
    assert stats['ignored_diagnostics'] == (0 if RAISE else 4), stats
    # rass is still up and answering
    pos = {'textDocument': {'uri': A}, 'position': R0['start']}
    assert await ask(client, 'textDocument/hover', pos)
    await shutdown(client)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
