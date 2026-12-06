#!/usr/bin/env python
"""Requests on a document no server handles get the method's empty
reply, never an error; the unknown-languageId warning is counted once
per languageId (SPEC-doc-filters §3, §4, SC 5)."""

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
    received,
    shutdown,
    uri,
)

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.css', 'css')
    await open_doc(client, 'b.css', 'css')
    td = {'textDocument': {'uri': uri('a.css')}}
    assert (
        await ask(client, 'textDocument/hover', {**td, 'position': R0['start']})
        is None
    )
    got = await ask(
        client,
        'textDocument/codeAction',
        {**td, 'range': R0, 'context': {'diagnostics': []}},
    )
    assert got == [], got
    got = await ask(client, 'textDocument/diagnostic', td)
    assert got == {'kind': 'full', 'items': []}, got
    stats = await ask(client, 'rass/stats', {})
    assert stats['unknown_language_warnings'] == 1, stats
    # A python document still reaches s1
    await open_doc(client, 'c.py', 'python')
    got = await ask(
        client,
        'textDocument/diagnostic',
        {'textDocument': {'uri': uri('c.py')}},
    )
    assert [d['message'] for d in got['items']] == ['s1'], got
    await shutdown(client)
    for s in ('s1', 's2'):
        css = [m for m in received(s) if 'a.css' in str(m.get('params'))]
        assert css == [], (s, css)
    for s in ('s1', 's2'):
        check_invariant(s)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
