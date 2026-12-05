#!/usr/bin/env python
"""s2 dies on didSave.  Open A (both publish), open B (only s2
non-empty): A is republished with s1's items only, B with [].
C, opened just before, waits on s2 alone: it is published within
$WITHIN_MS of the didSave, not at the 1 s aggregation timeout
(SPEC-crash-isolation §2 #10).  Unopened raw-c (only s2 non-empty)
gets []; unopened raw-d (both non-empty) gets nothing; raw-f, both
non-empty then cleared by s1, gets []; raw-e, likewise but then opened, ends
with s1's items, no raw clear after them (§2 #11)."""

import asyncio
import os
import time

from rassumfrassum.test2 import LspTestEndpoint, log

DIR = 'file:///tmp/diags'


def says(params):
    return sorted(d['message'] for d in params['diagnostics'])


async def publishes(client, want, times=1):
    """Read publishDiagnostics until TIMES came for each URI in WANT;
    the last of each URI."""
    got, n = {}, {}
    while any(n.get(u, 0) < times for u in want):
        p = await asyncio.wait_for(
            client.read_notification('textDocument/publishDiagnostics'), 10
        )
        got[p['uri']] = p
        n[p['uri']] = n.get(p['uri'], 0) + 1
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
    raw = {n: f'{DIR}/raw-{n}.py' for n in 'cdef'}
    raw_c, raw_d = raw['c'], raw['d']
    await client.notify('test/publishRaw', {'uris': list(raw.values())})
    # Raw-forwarded: one publish per server
    await publishes(client, set(raw.values()), times=2)
    await client.notify(
        'test/publishRaw',
        {'uris': [raw['e'], raw['f']], 'clear': True, 'only': 's1'},
    )
    await publishes(client, {raw['e'], raw['f']})
    doc = {'uri': raw['e'], 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await publishes(client, {raw['e']})
    c = f'{DIR}/c.py'
    doc = {'uri': c, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    t0 = time.monotonic()
    await client.notify('textDocument/didSave', {'textDocument': {'uri': a}})
    got = await publishes(client, {a, b, c, raw_c, raw['e'], raw['f']})
    took = time.monotonic() - t0
    # Anything more would come by now: the client's final view
    await asyncio.sleep(0.5)
    for m in client.drain_inbox():
        if m.get('method') == 'textDocument/publishDiagnostics':
            got[m['params']['uri']] = m['params']
    await client.assert_no_message_pending(0.5)
    assert says(got[raw_c]) == [], got[raw_c]
    assert says(got[raw['f']]) == [], got[raw['f']]
    assert says(got[raw['e']]) == ['s1 says'], got[raw['e']]
    assert raw_d not in got, got[raw_d]
    assert says(got[c]) == ['s1 says'], got[c]
    assert took < int(os.environ['WITHIN_MS']) / 1000, took
    assert len(says(got[a])) == 1 and 's1 says' in says(got[a])[0], got[a]
    assert says(got[b]) == [], got[b]
    log(
        'client', f"after s2 died: a {says(got[a])}, b {says(got[b])}, raw-c []"
    )
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
