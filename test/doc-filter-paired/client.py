#!/usr/bin/env python
"""prepareRename and rename go to the server given the document
(SPEC-doc-filters §4 PAIR)."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "doc-filter-routing"
    ),
)
from dfkit import (
    R0,
    ask,
    check_invariant,
    finish,
    open_doc,
    requests,
    shutdown,
    uri,
)

from rassumfrassum.test2 import LspTestEndpoint

A, B = uri('x.a'), uri('x.b')


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'x.a', 'a')
    await open_doc(client, 'x.b', 'b')
    for u, who in ((B, 's2'), (A, 's1')):
        pos = {'textDocument': {'uri': u}, 'position': R0['start']}
        got = await ask(client, 'textDocument/prepareRename', pos)
        assert got['placeholder'] == who, got
        await ask(client, 'textDocument/rename', {**pos, 'newName': 'z'})
    await shutdown(client)
    for s, u in (('s1', A), ('s2', B)):
        for m in ('textDocument/prepareRename', 'textDocument/rename'):
            assert requests(s, m) == [u], (s, m, requests(s, m))
        check_invariant(s)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
