#!/usr/bin/env python
"""Client for rass-didchangeconfig test.

The 'rass' key of workspace/didChangeConfiguration settings is
stripped, and a matching server gets its overlay merged in.
"""

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    await client.notify(
        'workspace/didChangeConfiguration',
        {'settings': {'x': 1, 'rass': {'s2': {'x': 2}}}},
    )

    echoes = {}
    for _ in range(2):
        params = await client.read_notification('custom/echo')
        echoes[params['server']] = params['settings']
        log('client', f'{params["server"]} got {params["settings"]}')

    assert echoes['s1'] == {'x': 1}, echoes
    assert echoes['s2'] == {'x': 2}, echoes
    log('client', 'All assertions passed')
    await client.byebye()


run_client(main)
