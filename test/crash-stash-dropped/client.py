#!/usr/bin/env python
"""s2 answers completion, then dies: resolving its item is answered
once, by the miss rule (SPEC-crash-isolation §2 #6, SPEC-RA §7)."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/stash.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    req = await client.request(
        'textDocument/completion',
        {'textDocument': {'uri': URI}, 'position': {'line': 0, 'character': 0}},
    )
    got = await asyncio.wait_for(client.read_response(req), timeout=10)
    result = got['result']
    items = result['items'] if isinstance(result, dict) else result
    item = next(i for i in items if i['label'] == 's2 item')
    # s2 exits after its reply: wait for rass to say so
    await asyncio.wait_for(
        client.read_notification('window/logMessage'), timeout=10
    )
    client.drain_inbox()
    req = await client.request('completionItem/resolve', item)
    got = await asyncio.wait_for(client.read_response(req), timeout=10)
    assert 'result' in got, got
    await client.assert_no_message_pending(0.5)
    log('client', f"resolve of s2's item answered once: {got['result']}")
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
