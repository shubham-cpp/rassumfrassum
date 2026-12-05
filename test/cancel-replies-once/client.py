#!/usr/bin/env python
"""
Client for cancel-replies-once.  Usage: client.py DIR

A cancelled request gets exactly one reply.  Read-only part: a
definition fan-out where s1 answers at once and s2 after 1 s; the
client cancels after s1's answer.  rass replies -32800 at once, then
says nothing more, not even when its old aggregation timer (3 s after
s1's answer) would have fired.  s2 still receives the cancel.
DIR holds the servers' --record files.
"""

import asyncio
import sys

from rassumfrassum.test2 import (
    LspTestEndpoint,
    log,
    read_record,
    scaled_timeout,
)

REQUEST_CANCELLED = -32800


def saw_cancel(rec_path: str, req_id: int) -> bool:
    return any(
        r.get('dir') == 'in'
        and r.get('method') == '$/cancelRequest'
        and r.get('params', {}).get('id') == req_id
        for r in read_record(rec_path)
    )


async def read_only_part(client: LspTestEndpoint, rec_dir: str) -> None:
    req_id = await client.request(
        'textDocument/definition',
        {
            'textDocument': {'uri': 'file:///tmp/x.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    # s1 answers at once: let its reply reach rass
    await asyncio.sleep(scaled_timeout(0.3))
    await client.notify('$/cancelRequest', {'id': req_id})

    msg = await client.read_message(timeout_sec=scaled_timeout(2))
    assert msg.get('id') == req_id, msg
    err = msg.get('error')
    assert err and err.get('code') == REQUEST_CANCELLED, msg
    assert 'result' not in msg, msg
    log('client', f'got {err}')

    # Past the old timer (3 s from s1's answer) and s2's reply (1 s)
    await client.assert_no_message_pending(scaled_timeout(4))
    assert saw_cancel(f'{rec_dir}/s2.rec', req_id), 's2 got no cancel'
    log('client', 'read-only part: one reply, s2 saw the cancel')


async def main() -> None:
    rec_dir = sys.argv[1]
    client = await LspTestEndpoint.create()
    await client.initialize()
    await read_only_part(client, rec_dir)
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
