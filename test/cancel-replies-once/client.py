#!/usr/bin/env python
"""
Client for cancel-replies-once.  Usage: client.py DIR

A cancelled request gets exactly one reply.  Read-only part: a
definition fan-out where s1 answers at once and s2 after 1 s; the
client cancels after s1's answer.  rass replies -32800 at once, then
says nothing more, not even when its old aggregation timer (3 s after
s1's answer) would have fired.  s2 still receives the cancel.
Non-idempotent part: workspace/executeCommand to s1, which finishes
the command only after it receives the cancel.  The client gets s1's
result, not -32800, and nothing after it.
Fallback part: the same with s2, which answers only after 5 s.  rass
replies -32800 when its fallback timer fires (3 s after the cancel)
and drops s2's late reply.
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


async def non_idempotent_part(client: LspTestEndpoint) -> None:
    req_id = await client.request(
        'workspace/executeCommand', {'command': 'test.slow', 'arguments': []}
    )
    await asyncio.sleep(scaled_timeout(0.3))
    await client.notify('$/cancelRequest', {'id': req_id})

    msg = await client.read_message(timeout_sec=scaled_timeout(2))
    assert msg.get('id') == req_id, msg
    assert msg.get('result') == {'done': 's1'}, msg
    # Past the fallback deadline (3 s after the cancel)
    await client.assert_no_message_pending(scaled_timeout(4))
    log('client', "non-idempotent part: got s1's own reply, once")


async def fallback_part(client: LspTestEndpoint) -> None:
    req_id = await client.request(
        'workspace/executeCommand', {'command': 'test.never', 'arguments': []}
    )
    await asyncio.sleep(scaled_timeout(0.3))
    await client.notify('$/cancelRequest', {'id': req_id})

    msg = await client.read_message(timeout_sec=scaled_timeout(4))
    assert msg.get('id') == req_id, msg
    err = msg.get('error')
    assert err and err.get('code') == REQUEST_CANCELLED, msg
    # Past s2's late reply (5 s after the request)
    await client.assert_no_message_pending(scaled_timeout(3))
    log('client', 'fallback part: -32800 once, late reply dropped')


async def main() -> None:
    rec_dir = sys.argv[1]
    client = await LspTestEndpoint.create()
    await client.initialize()
    await read_only_part(client, rec_dir)
    await non_idempotent_part(client)
    await fallback_part(client)
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
