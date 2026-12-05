#!/usr/bin/env python
"""
Completion items carry {"$rass": n} tokens; completionItem/resolve
reaches the item's origin with its original data, before and after
didChange; garbage data gets exactly one reply (SPEC-RA §7).
"""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

MODE = os.environ['MODE']
URI = 'file:///tmp/a.py'
COMPLETE = {
    'textDocument': {'uri': URI},
    'position': {'line': 0, 'character': 1},
}
ORIG = {'int': 7, 'str': 'x', 'dict': None, 'none': 'ABSENT'}


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


def kate(item):
    """What Kate sends back: a few fields, never sortText."""
    return {'label': item['label'], 'data': item['data']}


def want(server, kind):
    orig = ORIG[kind]
    if kind == 'dict':
        orig = {'k': server}
    return f'{server}|{orig!r}|{server}{kind}'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'languageId': 'python',
                'version': 1,
                'text': 'x\n',
            }
        },
    )
    got = await ask(client, 'textDocument/completion', COMPLETE)
    items = {i['label']: i for i in got['result']['items']}
    assert len(items) == 8, items
    tokens = [i['data'] for i in items.values()]
    for t in tokens:
        assert isinstance(t, dict) and list(t) == ['$rass'], t
    assert len({t['$rass'] for t in tokens}) == 8, tokens

    resolvers = ('s1', 's2') if MODE == 'both' else ('s1',)
    for label, item in items.items():
        server, kind = label.split('-')
        res = (await ask(client, 'completionItem/resolve', kate(item)))[
            'result'
        ]
        if server in resolvers:
            assert res['detail'] == want(server, kind), (label, res)
            # Re-wrapped under the same token
            assert res['data'] == item['data'], (label, res)
        else:
            # The origin cannot resolve: echoed, token intact
            assert res == kate(item), (label, res)
    log('client', 'resolves reached their origins')

    # didChange keeps the stash: still the origin
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': URI, 'version': 2},
            'contentChanges': [{'text': 'xy\n'}],
        },
    )
    item = items['s1-dict']
    res = (await ask(client, 'completionItem/resolve', kate(item)))['result']
    assert res['detail'] == want('s1', 'dict'), res
    # A resolve of the resolved item reaches the origin again
    res2 = await ask(client, 'completionItem/resolve', kate(res))
    assert res2['result']['detail'] == want('s1', 'dict'), res2
    assert res2['result']['data'] == item['data'], res2
    log('client', 'after didChange and a second resolve: still the origin')

    # Completion keeps 5 generations: the first one's tokens then miss
    for _ in range(5):
        await ask(client, 'textDocument/completion', COMPLETE)
    res = (await ask(client, 'completionItem/resolve', kate(item)))['result']
    if MODE == 'both':
        assert res == kate(item), res
    else:
        assert res['detail'] == "s1|'ABSENT'|None", res
    log('client', 'an evicted token follows the miss rule')

    # A token from a closed document misses too
    got = await ask(client, 'textDocument/completion', COMPLETE)
    item = {i['label']: i for i in got['result']['items']}['s1-dict']
    await client.notify('textDocument/didClose', {'textDocument': {'uri': URI}})
    res = (await ask(client, 'completionItem/resolve', kate(item)))['result']
    if MODE == 'both':
        assert res == kate(item), res
    else:
        assert res['detail'] == "s1|'ABSENT'|None", res
    log('client', 'a closed document\'s token follows the miss rule')

    # Garbage: exactly one reply.  With two resolvers, an echo; with
    # one, that resolver, a foreign token removed
    for data in ([], 'junk', {'$rass': 10**9}):
        res = await ask(
            client, 'completionItem/resolve', {'label': 'g', 'data': data}
        )
        res = res['result']
        if MODE == 'both':
            assert res == {'label': 'g', 'data': data}, (data, res)
        else:
            sent = 'ABSENT' if isinstance(data, dict) else data
            assert res['detail'] == f's1|{sent!r}|None', (data, res)
    log('client', 'garbage data answered once')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
