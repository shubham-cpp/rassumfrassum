#!/usr/bin/env python
"""A server's $/cancelRequest reaches the client with the id the client
saw (SPEC-core-protocol §4.3); a cancel for an unknown id is dropped."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify('test/askThenCancel', {})
    seen, _ = await asyncio.wait_for(
        client.read_request('workspace/configuration'), 30
    )
    cancel = await asyncio.wait_for(
        client.read_notification('$/cancelRequest'), 30
    )
    assert cancel == {'id': seen}, (cancel, seen)
    assert seen != 42, 'the test needs a remapped id that differs'
    # No cancel for id 77 (s1 never sent it)
    await client.assert_no_message_pending(timeout_sec=0.5)
    await client.respond(seen, [None])
    # Once answered, a cancel for it is dropped too
    await client.notify('test/cancelAgain', {})
    await client.assert_no_message_pending(timeout_sec=0.5)
    log('client', f'cancel carried {seen}: ok')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
