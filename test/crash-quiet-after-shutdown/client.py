#!/usr/bin/env python
"""Both servers exit after answering 'shutdown' ($MODE: 'id', or
'no-id' sent raw as Kate does): nothing reaches the client but the
'shutdown' reply (SPEC-crash-isolation §1)."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    if os.environ['MODE'] == 'id':
        req_id = await client.request('shutdown')
        reply = await asyncio.wait_for(client.read_response(req_id), 10)
        assert reply.get('result', 0) is None, reply
    else:
        await client.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
    # Both servers are gone by now; their deaths would be signalled
    await client.assert_no_message_pending(1.0)
    await client.notify('exit', {})
    await client.wait_eof(10)
    log('client', f"quiet after shutdown ({os.environ['MODE']})")


if __name__ == '__main__':
    asyncio.run(main())
