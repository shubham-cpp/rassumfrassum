#!/usr/bin/env python
"""Client for rass-didchangeconfig test.

The 'rass' key of workspace/didChangeConfiguration settings is
stripped, and a matching server gets its overlay merged in.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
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


if __name__ == '__main__':
    asyncio.run(main())
