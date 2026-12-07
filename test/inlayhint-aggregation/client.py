#!/usr/bin/env python
"""
inlayHint from two servers: concatenated, deduped on (position, label
text, kind), sorted by position, rank order kept at one position;
`data` is a token; resolve reaches the origin with its original data;
a hint from a server that cannot resolve is echoed.
"""

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/a.py'


def text(label):
    return (
        label if isinstance(label, str) else ''.join(p['value'] for p in label)
    )


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities']
    assert caps['inlayHintProvider'] == {'resolveProvider': True}, caps
    await client.did_open(URI, 'x = 1\ny\n')
    end = {'line': 2, 'character': 0}
    got = await client.ask(
        'textDocument/inlayHint',
        {
            'textDocument': {'uri': URI},
            'range': {'start': {'line': 0, 'character': 0}, 'end': end},
        },
        timeout=10,
    )
    hints = got['result']
    assert [text(h['label']) for h in hints] == ['c', 'a', 'd', 'b'], hints
    for h in hints:
        assert list(h['data']) == ['$rass'], h
    log('client', 'hints merged, deduped and sorted')

    by = {text(h['label']): h for h in hints}
    # s1 resolves: its original dict data reaches it
    for label in ('a', 'b'):
        h = by[label]
        res = (await client.ask('inlayHint/resolve', h, timeout=10))['result']
        assert res['tooltip'] == f"s1 got {{'n': {label!r}}}", res
        assert res['data'] == h['data'], res
    # s2 cannot resolve: echoed as sent
    for label in ('c', 'd'):
        res = (await client.ask('inlayHint/resolve', by[label], timeout=10))[
            'result'
        ]
        assert res == by[label], res
    log('client', 'resolves reach the origin or are echoed')
    await client.byebye()


run_client(main)
