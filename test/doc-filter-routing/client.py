#!/usr/bin/env python
"""didOpen/didChange/willSave/didSave/didClose reach only the servers
whose selector handles the document, the Ruby LSP reopen included; a
first-sight didChange reaches every server not excluded
(SPEC-doc-filters §3)."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfkit import (
    change,
    check_invariant,
    did,
    finish,
    notify_doc,
    open_doc,
    shutdown,
    uri,
)

from rassumfrassum.test2 import LspTestEndpoint

A, B, C = uri('a.py'), uri('b.ts'), uri('c.py')
OPEN, CHANGE, CLOSE = (
    'textDocument/didOpen',
    'textDocument/didChange',
    'textDocument/didClose',
)
SAVES = ['textDocument/willSave', 'textDocument/didSave', CLOSE]


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'b.ts', 'typescript')
    await change(client, 'a.py', 2)  # range-less: s1 reopens
    await change(client, 'b.ts', 2, ranged=True)
    for p in ('a.py', 'b.ts'):
        await notify_doc(client, 'textDocument/willSave', p, reason=1)
        await notify_doc(client, 'textDocument/didSave', p)
        await notify_doc(client, 'textDocument/didClose', p)
    # First sight on a didChange: no exclude in this preset -> all
    await change(client, 'c.py', 2, ranged=True)
    await notify_doc(client, 'textDocument/didSave', 'c.py')
    await shutdown(client)

    def seq(u, ms):
        return [(m, u) for m in ms]

    assert did('s1', A) == seq(A, [OPEN, CLOSE, OPEN, *SAVES]), did('s1', A)
    assert did('s3', A) == seq(A, [OPEN, CHANGE, *SAVES]), did('s3', A)
    assert did('s2', B) == seq(B, [OPEN, CHANGE, *SAVES]), did('s2', B)
    for s in ('s1', 's3'):
        assert did(s, B) == [], (s, did(s))
    assert did('s2', A) == [], did('s2')
    for s in ('s1', 's2', 's3'):
        assert did(s, C) == seq(C, [CHANGE, 'textDocument/didSave']), (
            s,
            did(s),
        )
        check_invariant(s, skip={C})
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
