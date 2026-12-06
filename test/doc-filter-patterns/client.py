#!/usr/bin/env python
"""Each document reaches exactly the servers whose selector matches;
an untracked node_modules URI skips the server excluding it; the
forwarded languageId is never rewritten (SPEC-doc-filters §1, §2, §4)."""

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
    received,
    requests,
    shutdown,
    uri,
)

from rassumfrassum.test2 import LspTestEndpoint

ALL = ('ts', 'toml', 'untitled', 'files', 'star', 'py')
UNTITLED = 'untitled:Untitled-1'
DOCS = {
    # uri: (languageId, servers given it)
    uri('pyproject.toml'): ('toml', {'toml', 'files', 'star'}),
    uri('sub/ruff.toml'): ('toml', {'toml', 'files', 'star'}),
    uri('other.toml'): ('toml', {'files', 'star'}),
    uri('a/node_modules/b/c/x.ts'): ('typescript', {'files', 'star'}),
    uri('b.ts'): ('typescript', {'ts', 'files', 'star'}),
    UNTITLED: ('python', {'untitled', 'star', 'py'}),
    uri('c.py'): ('kate-py', {'files', 'star', 'py'}),
}


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    for u, (lang, _) in DOCS.items():
        doc = {'uri': u, 'languageId': lang, 'version': 1, 'text': 'x\n'}
        await client.notify('textDocument/didOpen', {'textDocument': doc})
    # A definition peek: hover on a node_modules URI never opened
    peek = uri('a/node_modules/d/y.ts')
    pos = {'textDocument': {'uri': peek}, 'position': R0['start']}
    await ask(client, 'textDocument/hover', pos)
    await shutdown(client)
    opens = {
        s: {
            m['params']['textDocument']['uri']: m['params']['textDocument'][
                'languageId'
            ]
            for m in received(s)
            if m['method'] == 'textDocument/didOpen'
        }
        for s in ALL
    }
    for u, (lang, want) in DOCS.items():
        got = {s for s in ALL if u in opens[s]}
        assert got == want, (u, got, want)
        for s in got:
            assert opens[s][u] == lang, (s, u, opens[s][u])
    assert peek not in requests('ts', 'textDocument/hover'), requests(
        'ts', 'textDocument/hover'
    )
    assert any(peek in requests(s, 'textDocument/hover') for s in ALL)
    for s in ALL:
        check_invariant(s)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
