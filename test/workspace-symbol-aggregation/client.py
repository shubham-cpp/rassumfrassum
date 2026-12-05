#!/usr/bin/env python
"""
workspace/symbol from two servers, s1 answering last: rank order,
f deduped, SymbolInformation and WorkspaceSymbol mixed;
workspaceSymbol/resolve reaches the origin with no document open.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    syms = (await ask(client, 'workspace/symbol', {'query': ''}))['result']
    assert [s['name'] for s in syms] == ['f', 'g', 'h'], syms
    for s in syms:
        assert list(s['data']) == ['$rass'], s
    assert 'range' in syms[0]['location'], syms  # SymbolInformation
    assert 'range' not in syms[2]['location'], syms  # WorkspaceSymbol
    log('client', 'symbols by rank, deduped, mixed shapes')

    by = {s['name']: s for s in syms}
    for name, want in (('g', "s1 got None"), ('h', "s2 got {'id': 'h'}")):
        res = (await ask(client, 'workspaceSymbol/resolve', by[name]))['result']
        assert res['containerName'] == want, res
        assert 'range' in res['location'], res
        assert res['data'] == by[name]['data'], res
    log('client', 'resolves reach the origin with no document open')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
