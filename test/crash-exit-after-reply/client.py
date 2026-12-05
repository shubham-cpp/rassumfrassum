#!/usr/bin/env python
"""
s2 exits 0 after answering codeAction: both actions arrive, then the
Warning naming s2 with 'exited (rc 0)'; hover still works.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {'line': 0, 'character': 0}
    acts = await ask(
        client,
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': {'start': pos, 'end': pos},
            'context': {'diagnostics': []},
        },
    )
    titles = sorted(a['title'] for a in acts['result'])
    assert titles == ['s1 fix', 's2 fix'], acts
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    assert shown['type'] == 2, shown
    want = '[rass] s2 stopped (exited (rc 0)); other servers are unaffected.'
    assert shown['message'].startswith(want), shown
    hover = await ask(
        client,
        'textDocument/hover',
        {'textDocument': {'uri': URI}, 'position': pos},
    )
    assert hover.get('result'), hover
    log('client', 'codeAction from both, then the rc 0 Warning; hover works')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
