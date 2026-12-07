#!/usr/bin/env python
"""The semantic-tokens owner answers its documents; on a document it
was not given the reply is null and nobody else is asked (R6, D-02)."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "doc-filter-routing"
    ),
)
from dfkit import (
    ask,
    check_invariant,
    finish,
    open_doc,
    requests,
    shutdown,
    uri,
)
from test2 import LspTestEndpoint, run_client

A, B = uri('a.py'), uri('b.ts')
FULL = 'textDocument/semanticTokens/full'


async def main():
    client = await LspTestEndpoint.start()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'b.ts', 'typescript')
    got = await ask(client, FULL, {'textDocument': {'uri': A}})
    assert got['resultId'] == 's1', got
    got = await ask(client, FULL, {'textDocument': {'uri': B}})
    assert got is None, got
    await shutdown(client)
    assert requests('s1', FULL) == [A], requests('s1', FULL)
    assert requests('s2', FULL) == [], requests('s2', FULL)
    for s in ('s1', 's2'):
        check_invariant(s)
    await finish(client)


run_client(main)
