#!/usr/bin/env python
"""A published list with a non-object in it still reaches the
client, its diagnostics attributed (both modes)."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log

STREAM = '--stream' in sys.argv
A = 'file:///tmp/dndi/a.py'


async def main():
    client = await LspTestEndpoint.create()
    caps = {'textDocument': {'$streamingDiagnostics': True}} if STREAM else None
    await client.initialize(capabilities=caps)
    doc = {'uri': A, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    method = (
        '$/streamDiagnostics' if STREAM else 'textDocument/publishDiagnostics'
    )
    got = await asyncio.wait_for(client.read_notification(method), 3)
    real = [d for d in got['diagnostics'] if isinstance(d, dict)]
    assert [d['source'] for d in real] == ['s1'], got
    log(
        'client', f'{method}: {len(got["diagnostics"])} items, real one from s1'
    )
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
