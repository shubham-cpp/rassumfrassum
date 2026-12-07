#!/usr/bin/env python
"""
In streaming mode rass pulls diagnostics itself.  The first pull must
omit previousResultId rather than send null; later pulls send the
previous resultId.
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client, scaled_timeout

URI = 'file:///tmp/stream.py'


async def streamed(client: LspTestEndpoint) -> str:
    params = await asyncio.wait_for(
        client.read_notification('$/streamDiagnostics'), scaled_timeout(5)
    )
    return params['diagnostics'][0]['message']


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x\n')
    first = await streamed(client)
    assert first == 'prev=absent', first

    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': URI, 'version': 2},
            'contentChanges': [{'text': 'y\n'}],
        },
    )
    second = await streamed(client)
    assert second == 'prev=r1', second
    log('client', 'previousResultId omitted, then r1')
    await client.byebye()


run_client(main)
