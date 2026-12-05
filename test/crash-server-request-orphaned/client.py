#!/usr/bin/env python
"""s2 asks workspace/configuration and dies before the client
replies: the late reply is dropped quietly and hover still works
(SPEC-crash-isolation §2 #5)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/orphan.py'
POS = {'textDocument': {'uri': URI}, 'position': {'line': 0, 'character': 0}}


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    hover1 = await client.request('textDocument/hover', POS)
    cfg_id, _ = await asyncio.wait_for(
        client.read_request('workspace/configuration'), timeout=10
    )
    # Reply only once rass has told us s2 is gone
    await asyncio.wait_for(
        client.read_notification('window/logMessage'), timeout=10
    )
    await client.respond(cfg_id, [None])
    for req_id in (hover1, await client.request('textDocument/hover', POS)):
        hover = await asyncio.wait_for(client.read_response(req_id), timeout=10)
        assert hover.get('result'), hover
    log('client', 'late reply dropped; hover from s1')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
