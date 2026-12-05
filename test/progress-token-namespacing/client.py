#!/usr/bin/env python
"""Two servers both create progress token 1: the client sees two
distinct tokens, the same in 'create' and '$/progress', and a cancel
reaches only the owner, with its original token."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def read(client, pred, what):
    while True:
        msg = await asyncio.wait_for(client.read_message(), 30)
        if pred(msg):
            return msg
        log('client', f'skipping {msg.get("method")} waiting for {what}')


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    # A client-supplied workDoneToken passes unchanged (checked in s1.rec)
    req = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/rass-prog/a.py'},
            'position': {'line': 0, 'character': 0},
            'workDoneToken': 1,
        },
    )
    await asyncio.wait_for(client.read_response(req), 30)

    await client.notify('test/progressBegin', {})
    created, begun = [], {}
    while len(created) < 2 or len(begun) < 2:
        msg = await asyncio.wait_for(client.read_message(), 30)
        if msg.get('method') == 'window/workDoneProgress/create':
            created.append(msg['params']['token'])
            await client.respond(msg['id'], None)
        elif msg.get('method') == '$/progress':
            p = msg['params']
            begun[p['value']['title']] = p['token']
    log('client', f'created {created} begun {begun}')
    assert len(set(begun.values())) == 2, begun
    assert sorted(begun.values()) == sorted(created), (begun, created)

    # Cancel s2's progress: only s2 gets it, as int 1 (see run.sh)
    await client.notify(
        'window/workDoneProgress/cancel', {'token': begun['s2']}
    )

    await client.notify('test/progressEnd', {})
    ended = []
    while len(ended) < 2:
        msg = await read(
            client, lambda m: m.get('method') == '$/progress', 'end'
        )
        assert msg['params']['value']['kind'] == 'end', msg
        ended.append(msg['params']['token'])
    assert sorted(ended) == sorted(begun.values()), (ended, begun)

    # The mapping is gone after 'end': a token never created is verbatim
    await client.notify('test/progressRaw', {})
    for _ in range(2):
        msg = await read(
            client, lambda m: m.get('method') == '$/progress', 'raw'
        )
        assert msg['params']['token'] == 1, msg

    # E-24: the client refuses s1's create; s1's token is then verbatim
    await client.notify('test/progressBegin', {})
    seen = 0
    while seen < 4:
        msg = await asyncio.wait_for(client.read_message(), 30)
        seen += 1
        if msg.get('method') != 'window/workDoneProgress/create':
            continue
        if msg['params']['token'].startswith('0:'):
            await client.send_raw(
                {
                    'jsonrpc': '2.0',
                    'id': msg['id'],
                    'error': {'code': -32603, 'message': 'no'},
                }
            )
        else:
            await client.respond(msg['id'], None)
    req = await client.request('$/test/progressTokens', {})
    tokens = (await asyncio.wait_for(client.read_response(req), 30))['result']
    assert tokens == {'s1': [], 's2': ['1:1']}, tokens
    await client.notify('test/progressRaw', {})
    raw = {}
    while len(raw) < 2:
        msg = await read(
            client, lambda m: m.get('method') == '$/progress', 'raw'
        )
        raw[msg['params']['value']['message']] = msg['params']['token']
    assert raw == {'s1': 1, 's2': '1:1'}, raw
    log('client', 'ok')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
