#!/usr/bin/env python
"""After didChange on a.py, neither inter-file server is pulled for a
document outside its set: s1 (python) never for b.ts, s2 (typescript)
never for a.py (SPEC-doc-filters §5, SC 7)."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import change, finish, open_doc, requests, shutdown, uri

from rassumfrassum.test2 import LspTestEndpoint

A, B = uri('a.py'), uri('b.ts')


async def streamed(client, want):
    """Read $/streamDiagnostics until (uri, token-label) pairs WANT
    were all seen."""
    got = set()
    while not want <= got:
        p = await asyncio.wait_for(
            client.read_notification('$/streamDiagnostics'), 10
        )
        got.add((p['uri'], p['token'].rsplit('-', 1)[0]))
    return got


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'b.ts', 'typescript')
    await streamed(client, {(A, 's1'), (B, 's2')})
    await change(client, 'a.py', 2)
    await streamed(client, {(A, 's1')})
    await change(client, 'b.ts', 2)
    await streamed(client, {(B, 's2')})
    await asyncio.sleep(0.5)
    await shutdown(client)
    pulls = 'textDocument/diagnostic'
    assert set(requests('s1', pulls)) == {A}, requests('s1', pulls)
    assert set(requests('s2', pulls)) == {B}, requests('s2', pulls)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
