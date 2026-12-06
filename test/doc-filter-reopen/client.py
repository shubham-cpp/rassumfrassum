#!/usr/bin/env python
"""Re-open without didClose keeps the first set, with no synthetic
didClose (Eglot); Kate's didClose + didOpen gets a fresh set
(SPEC-doc-filters §3, SC 3).  $REOPEN_MODE is eglot or kate."""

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
    check_invariant,
    did,
    finish,
    notify_doc,
    open_doc,
    shutdown,
    uri,
)

from rassumfrassum.test2 import LspTestEndpoint

X = uri('x')
OPEN, CLOSE = 'textDocument/didOpen', 'textDocument/didClose'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'x', 'python')
    if os.environ['REOPEN_MODE'] == 'kate':
        await notify_doc(client, CLOSE, 'x')
        await open_doc(client, 'x', 'typescript', version=2)
        await shutdown(client)
        assert did('s1') == [(OPEN, X), (CLOSE, X)], did('s1')
        assert did('s2') == [(OPEN, X)], did('s2')
    else:
        await open_doc(client, 'x', 'typescript', version=2)
        await notify_doc(client, 'textDocument/didSave', 'x')
        await shutdown(client)
        assert did('s1') == [
            (OPEN, X),
            (OPEN, X),
            ('textDocument/didSave', X),
        ], did('s1')
        assert did('s2') == [], did('s2')
    for s in ('s1', 's2'):
        check_invariant(s)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
