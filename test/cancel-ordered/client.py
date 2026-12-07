#!/usr/bin/env python
"""Client for cancel-ordered: a definition and its cancel, written back
to back.  Exactly one reply: -32800."""

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    req = await client.request(
        'textDocument/definition',
        at('file:///tmp/rass-cancel/a.py'),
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


run_client(main)
