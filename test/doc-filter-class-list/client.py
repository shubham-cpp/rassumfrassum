#!/usr/bin/env python
"""A class-made hover list reaches only the servers given the document;
with none, the reply is null (SPEC-doc-filters §4, RA §1)."""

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

B, C = uri('b.ts'), uri('c.css')
HOVER = 'textDocument/hover'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'b.ts', 'typescript')
    await open_doc(client, 'c.css', 'css')
    got = await ask(
        client, HOVER, {'textDocument': {'uri': B}, 'position': R0['start']}
    )
    assert got['contents']['value'] == 's2', got
    got = await ask(
        client, HOVER, {'textDocument': {'uri': C}, 'position': R0['start']}
    )
    assert got is None, got
    await shutdown(client)
    assert requests('s1', HOVER) == [], requests('s1', HOVER)
    assert requests('s2', HOVER) == [B], requests('s2', HOVER)
    for s in ('s1', 's2'):
        check_invariant(s)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
