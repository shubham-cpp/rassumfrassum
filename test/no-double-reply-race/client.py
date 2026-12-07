#!/usr/bin/env python
"""Client for no-double-reply-race: a fanned-out hover is answered
exactly once, even when a target replies before rass has written the
request to every target."""

from test2 import LspTestEndpoint, at, log, run_client, scaled_timeout


async def main():
    client = await LspTestEndpoint.start()
    resp = await client.ask('textDocument/hover', at('file:///tmp/race.py'))
    assert 'result' in resp, resp
    log('client', f'hover answered: {resp}')
    # No second answer to the same id
    await client.assert_no_message_pending(scaled_timeout(1.5))
    log('client', 'answered once')
    await client.byebye()


run_client(main)
