#!/usr/bin/env python
"""Client for cancel-ordered: a definition and its cancel, written back
to back.  Exactly one reply: -32800."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    req = await client.request(
        'textDocument/definition',
        {
            'textDocument': {'uri': 'file:///tmp/rass-cancel/a.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    await client.notify('$/cancelRequest', {'id': req})
    msg = await client.read_message()
    assert (
        msg.get('id') == req and msg.get('error', {}).get('code') == -32800
    ), msg
    # The server's late [] must not follow
    await client.assert_no_message_pending(1.0)
    log('client', 'one -32800')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
