#!/usr/bin/env python
"""When every target of a fan-out request errors, the client gets one
error by precedence (SPEC-core-protocol §3.5)."""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client


async def definition_error(client, line):
    req = await client.request(
        'textDocument/definition',
        at('file:///tmp/rass-prec/a.py', line),
    )
    resp = await asyncio.wait_for(client.read_response(req), 30)
    assert 'error' in resp, resp
    return resp['error']


async def main():
    client = await LspTestEndpoint.start()

    # ServerCancelled (with data) beats RequestFailed
    got = await definition_error(client, 0)
    assert got == {
        'code': -32802,
        'message': 's1 failed',
        'data': {'retriggerRequest': False, 'from': 's1'},
    }, got
    # Both RequestFailed: s1's (launch order), labelled
    got = await definition_error(client, 1)
    assert got == {'code': -32803, 'message': '[s1] s1 failed'}, got
    log('client', 'ok')
    await client.byebye()


run_client(main)
