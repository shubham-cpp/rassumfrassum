#!/usr/bin/env python
"""s2 dies on didSave.  Open A (both publish), open B (only s2
non-empty): A is republished with s1's items only, B with [].
C, opened just before, waits on s2 alone: it is published within
$WITHIN_MS of the didSave, not at the 1 s aggregation timeout
(SPEC-crash-isolation §2 #10)."""

import asyncio
import os
import time

from rassumfrassum.test2 import LspTestEndpoint, log

DIR = 'file:///tmp/diags'


def says(params):
    return sorted(d['message'] for d in params['diagnostics'])


async def publishes(client, want):
    """Read publishDiagnostics until one came for each URI in WANT."""
    got = {}
    while not want <= got.keys():
        p = await asyncio.wait_for(
            client.read_notification('textDocument/publishDiagnostics'), 10
        )
        got[p['uri']] = p
    return got


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    a, b = f'{DIR}/a.py', f'{DIR}/b.py'
    for uri in (a, b):
        doc = {'uri': uri, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
        await client.notify('textDocument/didOpen', {'textDocument': doc})
    got = await publishes(client, {a, b})
    assert len(says(got[a])) == 2 and len(says(got[b])) == 1, got
    c = f'{DIR}/c.py'
    doc = {'uri': c, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    t0 = time.monotonic()
    await client.notify('textDocument/didSave', {'textDocument': {'uri': a}})
    got = await publishes(client, {a, b, c})
    took = time.monotonic() - t0
    assert says(got[c]) == ['s1 says'], got[c]
    assert took < int(os.environ['WITHIN_MS']) / 1000, took
    assert len(says(got[a])) == 1 and 's1 says' in says(got[a])[0], got[a]
    assert says(got[b]) == [], got[b]
    log('client', f"after s2 died: a {says(got[a])}, b {says(got[b])}")
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
