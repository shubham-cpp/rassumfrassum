#!/usr/bin/env python
"""A .ts hover reaches s2 though primary s1 handles only python; a
call-hierarchy follow-up is admitted by its item.uri
(SPEC-doc-filters §4, SC 6)."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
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

A, B = uri('a.py'), uri('b.ts')


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'b.ts', 'typescript')
    pos = {'textDocument': {'uri': B}, 'position': R0['start']}
    got = await ask(client, 'textDocument/hover', pos)
    assert got['contents']['value'] == 's2', got
    pos = {'textDocument': {'uri': A}, 'position': R0['start']}
    got = await ask(client, 'textDocument/hover', pos)
    assert got['contents']['value'] == 's1', got
    item = {
        'name': 'f',
        'kind': 12,
        'uri': B,
        'range': R0,
        'selectionRange': R0,
    }
    got = await ask(client, 'callHierarchy/incomingCalls', {'item': item})
    assert [c['from']['name'] for c in got] == ['s2'], got
    await shutdown(client)
    assert requests('s1', 'textDocument/hover') == [A], requests(
        's1', 'textDocument/hover'
    )
    assert requests('s2', 'textDocument/hover') == [B], requests(
        's2', 'textDocument/hover'
    )
    assert requests('s1', 'callHierarchy/incomingCalls') == []
    assert requests('s2', 'callHierarchy/incomingCalls') == [B]
    for s in ('s1', 's2'):
        check_invariant(s)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
