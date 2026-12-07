#!/usr/bin/env python
"""
workspace/symbol from two servers, s1 answering last: rank order,
f deduped, SymbolInformation and WorkspaceSymbol mixed;
workspaceSymbol/resolve reaches the origin with no document open.
"""

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    syms = (await client.ask('workspace/symbol', {'query': ''}, timeout=10))[
        'result'
    ]
    assert [s['name'] for s in syms] == ['f', 'g', 'h'], syms
    for s in syms:
        assert list(s['data']) == ['$rass'], s
    assert 'range' in syms[0]['location'], syms  # SymbolInformation
    assert 'range' not in syms[2]['location'], syms  # WorkspaceSymbol
    log('client', 'symbols by rank, deduped, mixed shapes')

    by = {s['name']: s for s in syms}
    for name, want in (('g', "s1 got None"), ('h', "s2 got {'id': 'h'}")):
        res = (
            await client.ask('workspaceSymbol/resolve', by[name], timeout=10)
        )['result']
        assert res['containerName'] == want, res
        assert 'range' in res['location'], res
        assert res['data'] == by[name]['data'], res
    log('client', 'resolves reach the origin with no document open')
    await client.byebye()


run_client(main)
