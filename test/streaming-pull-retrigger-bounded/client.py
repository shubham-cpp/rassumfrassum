#!/usr/bin/env python
"""Open a document, wait WAIT_MS while rass pulls (and maybe retries),
then check hover is still answered."""

import asyncio
import os

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/rass-retrigger/a.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, '', version=0)
    if os.environ.get('MODE') == 'sentinel':
        # A client pull in flight, then an edit: rass's own pull must
        # not send the in-flight marker as previousResultId
        pull = await client.request(
            'textDocument/diagnostic', {'textDocument': {'uri': URI}}
        )
        await client.notify(
            'textDocument/didChange',
            {
                'textDocument': {'uri': URI, 'version': 1},
                'contentChanges': [{'text': 'x'}],
            },
        )
        await asyncio.wait_for(client.read_response(pull), 30)
    await asyncio.sleep(int(os.environ['WAIT_MS']) / 1000)
    req = await client.request(
        'textDocument/hover',
        at(URI),
    )
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert resp.get('result'), resp
    client.drain_inbox()
    log('client', 'ok')
    await client.byebye()


run_client(main)
