#!/usr/bin/env python
"""A change rass's text mirror can't apply (a range without
positions) is dropped with a warning when a server needs the mirror
(--full s2 is full-sync), and goes through verbatim when none does:
the mirror isn't kept then."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log

FULL = '--full' in sys.argv
A = 'file:///tmp/dcmu/a.py'
BAD = {'range': {'start': {}, 'end': {}}, 'text': 'y'}
GOOD = {
    'range': {
        'start': {'line': 0, 'character': 1},
        'end': {'line': 0, 'character': 1},
    },
    'text': 'z',
}


async def change(client, version, change):
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': A, 'version': version},
            'contentChanges': [change],
        },
    )


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': A, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await change(client, 2, BAD)
    await change(client, 3, GOOD)
    got = {}
    while len(got) < 2:
        p = await client.read_notification('test/gotChange')
        got.setdefault(p['name'], p['params'])
    first = {n: p['contentChanges'] for n, p in got.items()}
    if FULL:
        assert first == {'s1': [GOOD], 's2': [{'text': 'xz\n'}]}, first
    else:
        assert first == {'s1': [BAD], 's2': [BAD]}, first
    log('client', f'first changes: {first}')
    client.drain_inbox()
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
