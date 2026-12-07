#!/usr/bin/env python
"""Client for no-double-reply-race: a fanned-out hover is answered
exactly once, even when a target replies before rass has written the
request to every target."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log, scaled_timeout


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    req_id = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/race.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    resp = await client.read_response(req_id)
    assert 'result' in resp, resp
    log('client', f'hover answered: {resp}')
    # No second answer to the same id
    await client.assert_no_message_pending(scaled_timeout(1.5))
    log('client', 'answered once')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
