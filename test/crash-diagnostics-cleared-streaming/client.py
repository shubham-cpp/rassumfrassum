#!/usr/bin/env python
"""--stream-diagnostics; s2 dies on didSave.  It streamed A (open,
non-empty; then changed to version 4), B (open, non-empty), D (open,
only pulled) and unopened raw-c: each gets $/streamDiagnostics with
s2's earlier token and diagnostics [], open ones at their current
version.  s1's token gets nothing (SPEC-crash-isolation §2 #12)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

DIR = 'file:///tmp/sdiags'


async def settle(client):
    """$/streamDiagnostics until 0.5 s of quiet."""
    got = []
    while True:
        try:
            got.append(
                await asyncio.wait_for(
                    client.read_notification('$/streamDiagnostics'), 0.5
                )
            )
        except asyncio.TimeoutError:
            return got


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize(
        capabilities={'textDocument': {'$streamingDiagnostics': True}}
    )
    a, b, d = f'{DIR}/a.py', f'{DIR}/b.py', f'{DIR}/d.py'
    raw_c = f'{DIR}/raw-c.py'
    for uri, ver in ((a, 3), (b, 5), (d, 7)):
        doc = {
            'uri': uri,
            'languageId': 'python',
            'version': ver,
            'text': 'x\n',
        }
        await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify('test/publishRaw', {'uris': [raw_c], 'only': 's2'})
    before = await settle(client)
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': a, 'version': 4},
            'contentChanges': [{'text': 'y\n'}],
        },
    )
    before += await settle(client)
    tokens = {}
    for p in before:
        for diag in p.get('diagnostics') or []:
            who = diag['message'].split()[0]
            assert tokens.setdefault(who, p['token']) == p['token'], p
    assert set(tokens) == {'s1', 's2'}, (tokens, before)
    await client.notify('textDocument/didSave', {'textDocument': {'uri': a}})
    after = await settle(client)
    got = {p['uri']: p for p in after}
    assert len(got) == len(after) == 4, after
    assert set(got) == {a, b, d, raw_c}, got
    for p in after:
        assert p['token'] == tokens['s2'] and p['diagnostics'] == [], p
    vers = {u: got[u].get('version') for u in (a, b, d)}
    assert vers == {a: 4, b: 5, d: 7}, vers
    assert 'version' not in got[raw_c], got[raw_c]  # never null
    client.drain_inbox()  # s2's stop notices
    await client.assert_no_message_pending(0.5)
    log('client', f"after s2 died: [] for {sorted(got)} under {tokens['s2']}")
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
