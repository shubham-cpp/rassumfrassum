#!/usr/bin/env python
"""didOpen/willSave/didSave/didClose reach only the servers whose
selector handles the document; a first-sight didChange reaches every
server not excluded (SPEC-doc-filters §3)."""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfkit import (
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


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    await open_doc(client, 'b.ts', 'typescript')
    for p in ('a.py', 'b.ts'):
        await notify_doc(client, 'textDocument/willSave', p, reason=1)
        await notify_doc(client, 'textDocument/didSave', p)
        await notify_doc(client, 'textDocument/didClose', p)
    # First sight on a didChange: no exclude in this preset -> both
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': C, 'version': 2},
            'contentChanges': [{'text': 'y\n'}],
        },
    )
    await notify_doc(client, 'textDocument/didSave', 'c.py')
    await shutdown(client)

    seq = [
        'textDocument/didOpen',
        'textDocument/willSave',
        'textDocument/didSave',
        'textDocument/didClose',
    ]
    assert did('s1', A) == [(m, A) for m in seq], did('s1')
    assert did('s2', B) == [(m, B) for m in seq], did('s2')
    assert did('s1', B) == [], did('s1')
    assert did('s2', A) == [], did('s2')
    for s in ('s1', 's2'):
        assert did(s, C) == [
            ('textDocument/didChange', C),
            ('textDocument/didSave', C),
        ], (s, did(s))
        check_invariant(s, skip={C})
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
