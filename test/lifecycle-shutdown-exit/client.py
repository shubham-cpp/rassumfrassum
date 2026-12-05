#!/usr/bin/env python
"""
Client for lifecycle-shutdown-exit.  Usage: client.py MODE DIR

MODE is how the client ends the session:
  kate         id-less 'shutdown' and 'exit' sent back to back
  eglot        'shutdown' request, whose reply must be null, then 'exit'
  no-shutdown  'exit' only
DIR holds the servers' --record files.  After rass closes our stdin,
check that each server saw a 'shutdown' request before 'exit' and
exited with the status LSP asks for.
"""

import asyncio
import glob
import sys

from rassumfrassum.test2 import (
    LspTestEndpoint,
    log,
    read_record,
    scaled_timeout,
)


async def main():
    mode, rec_dir = sys.argv[1], sys.argv[2]
    client = await LspTestEndpoint.create()
    await client.initialize()

    if mode == 'kate':
        await client.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
        await client.send_raw({'jsonrpc': '2.0', 'method': 'exit'})
    elif mode == 'eglot':
        req_id = await client.request('shutdown')
        resp = await client.read_response(req_id)
        assert 'result' in resp and resp['result'] is None, resp
        await client.notify('exit', None)
    elif mode == 'no-shutdown':
        await client.notify('exit', None)
    else:
        raise SystemExit(f'unknown mode {mode}')

    await client.wait_eof(scaled_timeout(10))
    log('client', 'rass closed the connection')

    records = sorted(glob.glob(f'{rec_dir}/*.rec'))
    assert len(records) == 2, records
    for path in records:
        rec = read_record(path)
        methods = [
            (r.get('method'), 'id' in r) for r in rec if r.get('dir') == 'in'
        ]
        if mode != 'no-shutdown':
            assert ('shutdown', True) in methods, (path, methods)
            assert ('exit', False) in methods, (path, methods)
            assert methods.index(('shutdown', True)) < methods.index(
                ('exit', False)
            ), (path, methods)
        want = 1 if mode == 'no-shutdown' else 0
        assert rec[-1] == {'exit': want}, (path, rec[-1])
    log('client', f'{mode}: records ok')


if __name__ == '__main__':
    asyncio.run(main())
