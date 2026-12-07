#!/usr/bin/env python
"""
Responses that are lists, from a request rass sends to several
servers, are concatenated by the generic merge.
"""

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    result = (await client.ask('workspace/symbol', {'query': ''}))['result']
    names = {s['name'] for s in result}
    assert names == {'alpha', 'beta'}, result
    log('client', f'got symbols {sorted(names)}')
    await client.byebye()


run_client(main)
