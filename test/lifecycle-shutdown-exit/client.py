#!/usr/bin/env python
"""
Client for lifecycle-shutdown-exit.  Usage: client.py MODE DIR

MODE is how the client ends the session:
  kate         id-less 'shutdown' and 'exit' sent back to back
  eglot        'shutdown' request, whose reply must be null, then 'exit'
  no-shutdown  'exit' only
  stubborn     as kate, but s2 ignores 'exit' (run.sh gives it
               --ignore-exit), so rass must kill it
  slow-reply   as kate, but s2 answers 'shutdown' 1 s late: its 'exit'
               must wait for that reply
  never-replies  as eglot, but s2 never answers 'shutdown': the client
               still gets null, and s2 still gets 'exit'
  eof-while-held  as kate with s2 as in never-replies, then the client
               closes its output while s2's 'exit' is held: the hold
               ends at once, s2 still gets 'exit', and rc 0
  dies-on-shutdown  as eglot, but s2 exits on 'shutdown' without a
               reply: rass answers the client at once, not after
               SHUTDOWN_REPLY_TIMEOUT_S
DIR holds the servers' --record and --pid-file files.  After rass
closes our stdin, check that each server saw a 'shutdown' request
before 'exit' and exited with the status LSP asks for, and that no
server process is left.
"""

import asyncio
import glob
import os
import sys
import time

from rassumfrassum.test2 import (
    LspTestEndpoint,
    log,
    pid_alive,
    read_record,
    scaled_timeout,
)


def read_pids(path: str) -> list[int]:
    with open(path, encoding='utf-8') as f:
        return [int(line) for line in f if line.strip()]


async def main():
    mode, rec_dir = sys.argv[1], sys.argv[2]
    client = await LspTestEndpoint.create()
    await client.initialize()

    if mode in ('kate', 'stubborn', 'slow-reply'):
        await client.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
        await client.send_raw({'jsonrpc': '2.0', 'method': 'exit'})
    elif mode in ('eglot', 'never-replies', 'dies-on-shutdown'):
        t0 = time.monotonic()
        req_id = await client.request('shutdown')
        resp = await client.read_response(req_id)
        assert 'result' in resp and resp['result'] is None, resp
        if mode == 'dies-on-shutdown':
            took = time.monotonic() - t0
            assert took < 1.5, f'shutdown reply took {took:.2f}s'
        await client.notify('exit', None)
    elif mode == 'no-shutdown':
        await client.notify('exit', None)
    elif mode == 'eof-while-held':
        await client.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
        await client.send_raw({'jsonrpc': '2.0', 'method': 'exit'})
        # sys.stdout does not own fd 1: close it, so rass sees EOF
        client.writer.close()
        await asyncio.sleep(0)
        os.close(1)
        t0 = time.monotonic()
    else:
        raise SystemExit(f'unknown mode {mode}')

    # rass reaps in at most 2 * EXIT_GRACE_S (1 s); allow 3 times that
    await client.wait_eof(scaled_timeout(10))
    log('client', 'rass closed the connection')
    if mode == 'eof-while-held':
        # Not SHUTDOWN_REPLY_TIMEOUT_S (2 s) for s2's held 'exit': EOF
        # releases it, and s2 exits on it at once
        took = time.monotonic() - t0
        assert took < 1.5, f'rass took {took:.2f}s after EOF'

    for path in sorted(glob.glob(f'{rec_dir}/*.pid')):
        alive = [pid for pid in read_pids(path) if pid_alive(pid)]
        assert not alive, (path, alive)

    records = sorted(glob.glob(f'{rec_dir}/*.rec'))
    assert len(records) == 2, records
    for path in records:
        rec = read_record(path)
        methods = [
            (r.get('method'), 'id' in r) for r in rec if r.get('dir') == 'in'
        ]
        if mode == 'dies-on-shutdown' and path.endswith('s2.rec'):
            pass
        elif mode != 'no-shutdown':
            assert ('shutdown', True) in methods, (path, methods)
            assert ('exit', False) in methods, (path, methods)
            assert methods.index(('shutdown', True)) < methods.index(
                ('exit', False)
            ), (path, methods)
        if mode == 'slow-reply' and path.endswith('s2.rec'):
            order = [
                (r.get('dir'), r.get('method'))
                for r in rec
                if r.get('method') in ('shutdown', 'exit')
            ]
            assert order.index(('out', 'shutdown')) < order.index(
                ('in', 'exit')
            ), (path, order)
        if mode == 'stubborn' and path.endswith('s2.rec'):
            continue  # killed, so it recorded no exit
        if mode == 'dies-on-shutdown' and path.endswith('s2.rec'):
            assert rec[-1] == {'exit': 3}, (path, rec[-1])
            continue  # gone before its 'exit'
        want = 1 if mode == 'no-shutdown' else 0
        assert rec[-1] == {'exit': want}, (path, rec[-1])
    log('client', f'{mode}: records ok')


if __name__ == '__main__':
    asyncio.run(main())
