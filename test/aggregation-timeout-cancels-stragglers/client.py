#!/usr/bin/env python
"""s2 never answers a fan-out definition: on the aggregation timeout
the client gets s1's result alone."""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    uri = 'file:///tmp/rass-stragglers/a.py'
    await client.did_open(uri, 'x\nfoo\n')
    req = await client.request(
        'textDocument/definition',
        at(uri),
    )
    resp = await asyncio.wait_for(client.read_response(req), timeout=20)
    result = resp.get('result')
    assert isinstance(result, list) and len(result) == 1, resp
    log('client', "got s1's result alone")
    await client.byebye()


run_client(main)
