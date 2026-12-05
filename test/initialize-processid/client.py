#!/usr/bin/env python
"""Client for initialize-processid: send our own pid as processId; the
server must see rass's instead (SPEC-core-protocol §2.7)."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    req_id = await client.request(
        'initialize',
        {'processId': os.getpid(), 'rootUri': None, 'capabilities': {}},
    )
    reply = await client.read_response(req_id)
    exp = reply['result']['capabilities'].get('experimental', {})
    assert exp.get('processIdIsParent') is True, reply
    await client.notify('initialized', {})
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
