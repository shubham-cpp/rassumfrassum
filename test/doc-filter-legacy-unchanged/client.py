#!/usr/bin/env python
"""Without selectors every server records every did* notification, as
before doc-filters (SPEC-doc-filters US2, E-15)."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import change, did, finish, notify_doc, open_doc, shutdown, uri

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'b.ts', 'typescript')
    await open_doc(client, 'c.css', 'css')
    await change(client, 'a.py', 2, ranged=True)
    await change(client, 'b.ts', 2)
    await change(client, 'd.rs', 2, ranged=True)  # first sight
    for p in ('a.py', 'b.ts', 'c.css'):
        await notify_doc(client, 'textDocument/willSave', p, reason=1)
        await notify_doc(client, 'textDocument/didSave', p)
        await notify_doc(client, 'textDocument/didClose', p)
    await shutdown(client)
    want = did('s1')
    assert len(want) == 3 + 3 + 9, want
    assert [u for _, u in want[:3]] == [uri('a.py'), uri('b.ts'), uri('c.css')]
    for s in ('s2', 's3'):
        assert did(s) == want, (s, did(s), want)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
