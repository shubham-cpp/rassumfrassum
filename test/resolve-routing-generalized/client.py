#!/usr/bin/env python
"""
Completion items, code actions, inlay hints and workspace symbols
carry {"$rass": n} tokens; their resolve reaches the item's origin
with its original data, before and after didChange; garbage data
gets exactly one reply (SPEC-RA §7).
"""

import os

from test2 import LspTestEndpoint, at, log, run_client

MODE = os.environ['MODE']
URI = 'file:///tmp/a.py'
COMPLETE = at(URI, 0, 1)
RANGE = {'start': {'line': 0, 'character': 0}, 'end': COMPLETE['position']}
# family: (parent method, its params, resolve method, the item's name)
FAMILIES = {
    'completion': (
        'textDocument/completion',
        COMPLETE,
        'completionItem/resolve',
        'label',
    ),
    'codeAction': (
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': RANGE,
            'context': {'diagnostics': []},
        },
        'codeAction/resolve',
        'title',
    ),
    'inlayHint': (
        'textDocument/inlayHint',
        {'textDocument': {'uri': URI}, 'range': RANGE},
        'inlayHint/resolve',
        'label',
    ),
    'workspaceSymbol': (
        'workspace/symbol',
        {'query': ''},
        'workspaceSymbol/resolve',
        'name',
    ),
}
ORIG = {'int': 7, 'str': 'x', 'dict': None, 'none': 'ABSENT'}


def kate(item, key='label'):
    """What Kate sends back: a few fields, never sortText."""
    return {key: item[key], 'data': item['data']}


def items_of(result):
    return result['items'] if isinstance(result, dict) else result


async def check_commands(client, items):
    """Commands the actions carried reach their emitter; a bare
    Command is not wrapped."""
    for server in ('s1', 's2'):
        bare = items.pop(f'{server} bare')
        assert 'data' not in bare, bare
        for cmd in (f'{server}.cmd', f'{server}.bare'):
            got = await client.ask(
                'workspace/executeCommand', {'command': cmd}, timeout=10
            )
            assert got['result'] == f'{server} ran {cmd}', got
    log('client', 'codeAction: commands reach their emitter')


async def check_family(client, family):
    """FAMILY's items carry distinct tokens; each resolve reaches the
    origin, or is echoed; garbage data gets one reply."""
    parent, params, resolve, key = FAMILIES[family]
    got = await client.ask(parent, params, timeout=10)
    items = {i[key]: i for i in items_of(got['result'])}
    if family == 'codeAction':
        await check_commands(client, items)
    assert len(items) == 8, items
    tokens = [i['data'] for i in items.values()]
    for t in tokens:
        assert isinstance(t, dict) and list(t) == ['$rass'], t
    assert len({t['$rass'] for t in tokens}) == 8, tokens

    resolvers = ('s1', 's2') if MODE == 'both' else ('s1',)
    for name, item in items.items():
        server, kind = name.split('-')
        res = (await client.ask(resolve, kate(item, key), timeout=10))['result']
        if server in resolvers:
            assert res['detail'] == want(server, kind), (name, res)
            # Re-wrapped under the same token
            assert res['data'] == item['data'], (name, res)
        else:
            # The origin cannot resolve: echoed, token intact
            assert res == kate(item, key), (name, res)
    # The commands of resolved items reach their emitter too
    for server in resolvers:
        cmd = f'{server}.resolved'
        got = await client.ask(
            'workspace/executeCommand', {'command': cmd}, timeout=10
        )
        assert got['result'] == f'{server} ran {cmd}', got
    log('client', f'{family}: resolves reached their origins')

    # Garbage: exactly one reply.  With two resolvers, an echo; with
    # one, that resolver, a foreign token removed
    for data in ([], 'junk', {'$rass': 10**9}):
        res = (await client.ask(resolve, {key: 'g', 'data': data}, timeout=10))[
            'result'
        ]
        if MODE == 'both':
            assert res == {key: 'g', 'data': data}, (data, res)
        else:
            sent = 'ABSENT' if isinstance(data, dict) else data
            assert res['detail'] == f's1|{sent!r}|None', (data, res)
    log('client', f'{family}: garbage data answered once')
    return items


def want(server, kind):
    orig = ORIG[kind]
    if kind == 'dict':
        orig = {'k': server}
    return f'{server}|{orig!r}|{server}{kind}'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x\n')
    for family in FAMILIES:
        items = await check_family(client, family)
        if family == 'completion':
            first = items

    items = first
    # didChange keeps the stash: still the origin
    await client.did_change(URI, 2, 'xy\n')
    item = items['s1-dict']
    res = (await client.ask('completionItem/resolve', kate(item), timeout=10))[
        'result'
    ]
    assert res['detail'] == want('s1', 'dict'), res
    # A resolve of the resolved item reaches the origin again
    res2 = await client.ask('completionItem/resolve', kate(res), timeout=10)
    assert res2['result']['detail'] == want('s1', 'dict'), res2
    assert res2['result']['data'] == item['data'], res2
    log('client', 'after didChange and a second resolve: still the origin')

    # Completion keeps 5 generations: the first one's tokens then miss
    for _ in range(5):
        await client.ask('textDocument/completion', COMPLETE, timeout=10)
    res = (await client.ask('completionItem/resolve', kate(item), timeout=10))[
        'result'
    ]
    if MODE == 'both':
        assert res == kate(item), res
    else:
        assert res['detail'] == "s1|'ABSENT'|None", res
    log('client', 'an evicted token follows the miss rule')

    # A token from a closed document misses too
    got = await client.ask('textDocument/completion', COMPLETE, timeout=10)
    item = {i['label']: i for i in got['result']['items']}['s1-dict']
    await client.notify('textDocument/didClose', {'textDocument': {'uri': URI}})
    res = (await client.ask('completionItem/resolve', kate(item), timeout=10))[
        'result'
    ]
    if MODE == 'both':
        assert res == kate(item), res
    else:
        assert res['detail'] == "s1|'ABSENT'|None", res
    log('client', 'a closed document\'s token follows the miss rule')

    await client.byebye()


run_client(main)
