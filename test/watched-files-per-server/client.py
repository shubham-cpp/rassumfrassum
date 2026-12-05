#!/usr/bin/env python
"""Each server gets one didChangeWatchedFiles per client notification,
with only the changes its watchers match, by pattern and kind
(SPEC-core-protocol §5.2, §5.3).  Unregistered watchers stop matching.

argv[1] is the directory holding the servers' --record files."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log, read_record

CREATED, CHANGED, DELETED = 1, 2, 3


def ch(path, kind):
    return {'uri': f'file:///w/{path}', 'type': kind}


async def answer_all(client, method, n):
    """Answer N server requests METHOD with null."""
    for _ in range(n):
        req_id, _params = await asyncio.wait_for(
            client.read_request(method), 30
        )
        await client.respond(req_id, None)


def got(rec_dir, name):
    return [
        r['params']['changes']
        for r in read_record(f'{rec_dir}/{name}.rec')
        if r.get('dir') == 'in'
        and r.get('method') == 'workspace/didChangeWatchedFiles'
    ]


async def main():
    rec_dir = sys.argv[1]
    client = await LspTestEndpoint.create()
    await client.initialize()

    await client.notify('test/register', {})
    await answer_all(client, 'client/registerCapability', 3)
    await client.notify(
        'workspace/didChangeWatchedFiles',
        {
            'changes': [
                ch('src/a/b.py', CHANGED),
                ch('x.toml', CHANGED),
                ch('src/a/c.py', CREATED),
            ]
        },
    )

    await client.notify('test/unregister', {})
    # s3 unregisters nothing: rass answers it, the client never sees it
    await answer_all(client, 'client/unregisterCapability', 2)
    await client.notify(
        'workspace/didChangeWatchedFiles',
        {'changes': [ch('src/d.py', CREATED), ch('y.toml', DELETED)]},
    )

    # 'shutdown' reaches every server after the notifications above
    req = await client.request('shutdown')
    await asyncio.wait_for(client.read_response(req), 30)
    want = {
        's1': [[ch('src/a/c.py', CREATED)]],
        's2': [[ch('x.toml', CHANGED)], [ch('y.toml', DELETED)]],
        's3': [[ch('src/a/b.py', CHANGED)]],
    }
    for name, changes in want.items():
        assert got(rec_dir, name) == changes, (name, got(rec_dir, name))
    log('client', 'each server got only its changes, once')
    await client.notify('exit', {})


if __name__ == '__main__':
    asyncio.run(main())
