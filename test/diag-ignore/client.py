#!/usr/bin/env python
"""Codes A and C never reach the client on P1 (tracked, aggregated), P2
(tracked, streamed) or P3 (untracked u.py); a dropped diagnostic's
data is never stashed, and the drops are counted (SPEC-doc-filters §6)."""

import asyncio
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import ask, change, finish, open_doc, shutdown, uri

from rassumfrassum.test2 import LspTestEndpoint

A, U = uri('a.py'), uri('u.py')
MODE = os.environ['DIAG_MODE']
METHOD = {
    'push': 'textDocument/publishDiagnostics',
    'stream': '$/streamDiagnostics',
    'spull': '$/streamDiagnostics',
}.get(MODE)


async def codes(client, want):
    """{uri: codes} of the next diagnostics for every URI in WANT."""
    got = {}
    while set(got) != want:
        p = await asyncio.wait_for(client.read_notification(METHOD), 10)
        if p['uri'] in want:
            got[p['uri']] = [d['code'] for d in p.get('diagnostics', [])]
    return got


async def pulled(client):
    """P4: the codes of a client pull of a.py (rass sends no pull for
    an unopened URI, SPEC-RA §3)."""
    got = {}
    for u in (A,):
        r = await ask(
            client, 'textDocument/diagnostic', {'textDocument': {'uri': u}}
        )
        got[u] = [d['code'] for d in r.get('items', [])]
    return got


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client, 'a.py', 'python')
    if MODE in ('pull', 'spull'):
        await pull_main(client)
        return
    got = await codes(client, {A, U})
    assert got == {A: ['B'], U: ['B']}, got
    await change(client, 'a.py', 2)
    got = await codes(client, {A, U})
    assert got == {A: ['B'], U: ['B']}, got
    stats = await ask(client, 'rass/stats', {})
    assert stats['ignored_diagnostics'] == 8, stats
    # Only a.py's B is stashed, once in each of the two generations
    # a diagnostic scope keeps (A would make it 4; u.py is untracked)
    assert stats['stash'] == 2, stats
    await shutdown(client)
    await finish(client)


async def pull_main(client):
    if MODE == 'pull':
        got = await pulled(client)
        assert got == {A: ['B']}, got
        await change(client, 'a.py', 2)
        got = await pulled(client)
        assert got == {A: ['B']}, got
        want_ignored = 4
    else:
        # P5: rass pulls a.py itself on open and on change
        assert await codes(client, {A}) == {A: ['B']}
        await change(client, 'a.py', 2)
        assert await codes(client, {A}) == {A: ['B']}
        want_ignored = 4
    stats = await ask(client, 'rass/stats', {})
    assert stats['ignored_diagnostics'] == want_ignored, stats
    await shutdown(client)
    await finish(client)


if __name__ == '__main__':
    asyncio.run(main())
