#!/usr/bin/env python
"""Client for request-no-params: a request without params is forwarded
without params, and an empty object stays an empty object."""

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    resp = await client.ask('custom/echo')
    assert resp.get('result', {}).get('absent') is True, resp
    resp = await client.ask('custom/echo', {'k': 1})
    assert resp.get('result', {}).get('params') == {'k': 1}, resp
    log('client', 'absent params stay absent')
    await client.byebye()


run_client(main)
