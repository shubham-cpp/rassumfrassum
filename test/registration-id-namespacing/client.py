#!/usr/bin/env python
"""Registration ids are namespaced per server (SPEC-core-protocol §4.1):
two servers' "w" reach the client as "0:w" and "1:w", each server's
watchers are its own, an unregister removes only the owner's, a
refused register is dropped, and an unregister of only unknown ids is
answered null by rass.

argv[1] is the directory holding the servers' --record files."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log, read_record

CHANGED = 2


def ch(path):
    return {'uri': f'file:///w/{path}', 'type': CHANGED}


def watch(pattern):
    return [{'globPattern': pattern}]


async def read_req(client, method):
    return await asyncio.wait_for(client.read_request(method), 30)


async def changed(client, *paths):
    await client.notify(
        'workspace/didChangeWatchedFiles', {'changes': [ch(p) for p in paths]}
    )


def got(rec, name):
    return [
        r['params']['changes']
        for r in rec[name]
        if r.get('dir') == 'in'
        and r.get('method') == 'workspace/didChangeWatchedFiles'
    ]


async def main():
    rec_dir = sys.argv[1]
    client = await LspTestEndpoint.create()
    await client.initialize()

    # Both register "w"
    await client.notify(
        'test/register',
        {
            's1': [{'id': 'w', 'watchers': watch('*.py')}],
            's2': [{'id': 'w', 'watchers': watch('*.toml')}],
        },
    )
    seen = set()
    for _ in range(2):
        req_id, params = await read_req(client, 'client/registerCapability')
        seen |= {r['id'] for r in params['registrations']}
        await client.respond(req_id, None)
    assert seen == {'0:w', '1:w'}, seen
    await changed(client, 'pkg/a.py')

    # The client refuses s2's "v"
    await client.notify(
        'test/register', {'s2': [{'id': 'v', 'watchers': watch('*.md')}]}
    )
    req_id, params = await read_req(client, 'client/registerCapability')
    assert [r['id'] for r in params['registrations']] == ['1:v'], params
    await client.send_raw(
        {
            'jsonrpc': '2.0',
            'id': req_id,
            'error': {'code': -32603, 'message': 'refused'},
        }
    )
    await changed(client, 'x.md')

    # s1 unregisters "w"
    await client.notify('test/unregister', {'s1': ['w']})
    req_id, params = await read_req(client, 'client/unregisterCapability')
    assert [u['id'] for u in params['unregisterations']] == ['0:w'], params
    await client.respond(req_id, None)

    # s2 unregisters only an unknown id: rass answers it
    await client.notify('test/unregister', {'s2': ['nope']})
    await changed(client, 'b.py', 'c.toml')
    await client.assert_no_message_pending(1.0)

    # 'shutdown' reaches every server after the notifications above
    req = await client.request('shutdown')
    await asyncio.wait_for(client.read_response(req), 30)
    rec = {n: read_record(f'{rec_dir}/{n}.rec') for n in ('s1', 's2')}
    assert got(rec, 's1') == [[ch('pkg/a.py')]], got(rec, 's1')
    assert got(rec, 's2') == [[ch('c.toml')]], got(rec, 's2')
    replies = [
        r
        for r in rec['s2']
        if r.get('dir') == 'in' and 'method' not in r and 'result' in r
    ]
    assert any(r['result'] is None for r in replies[1:]), replies
    assert len(replies) == 2, replies  # "w" by the client, "nope" by rass
    log('client', 'registration ids are per server')
    await client.notify('exit', {})


if __name__ == '__main__':
    asyncio.run(main())
