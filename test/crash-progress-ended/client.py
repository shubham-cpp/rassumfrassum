#!/usr/bin/env python
"""s2 creates and begins token 1, creates token 2 without beginning
it, and dies on didSave: the client gets one $/progress end, for the
token it saw in s2's begin (SPEC-crash-isolation §2 #9)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/progress.py'


async def answer_creates(client, n):
    for _ in range(n):
        req_id, _ = await asyncio.wait_for(
            client.read_request('window/workDoneProgress/create'), timeout=10
        )
        await client.respond(req_id, None)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify('test/progressBegin', {})
    await answer_creates(client, 2)
    begins = {}
    while len(begins) < 2:
        p = await asyncio.wait_for(
            client.read_notification('$/progress'), timeout=10
        )
        begins[p['value']['title']] = p['token']
    await client.notify('test/progressCreate', {})
    await answer_creates(client, 2)
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify('textDocument/didSave', {'textDocument': {'uri': URI}})
    end = await asyncio.wait_for(
        client.read_notification('$/progress'), timeout=10
    )
    assert end['token'] == begins['s2'], (end, begins)
    assert end['value']['kind'] == 'end', end
    assert end['value']['message'].endswith(' exited'), end
    assert end['value']['message'].startswith('[rass] '), end
    log('client', f'ended {end}')
    await asyncio.wait_for(
        client.read_notification('window/logMessage'), timeout=10
    )
    stray = [m for m in client.drain_inbox() if m.get('method') == '$/progress']
    assert not stray, stray
    await client.assert_no_message_pending(1.0)
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
