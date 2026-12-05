#!/usr/bin/env python
"""s2 owns semantic tokens (legend 's2'); it dies on didSave: full,
delta and range then answer null at once."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/sticky.py'
DOC = {'textDocument': {'uri': URI}}
RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 1, 'character': 0},
}


async def ask(client, method, params):
    req_id = await client.request(method, params)
    resp = await asyncio.wait_for(client.read_response(req_id), 5)
    assert 'error' not in resp, resp
    return resp['result']


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    legend = init['result']['capabilities']['semanticTokensProvider']['legend']
    assert legend['tokenTypes'] == ['s2'], legend
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    full = 'textDocument/semanticTokens/full'
    assert (await ask(client, full, DOC))['resultId'] == 's2'
    await client.notify('textDocument/didSave', DOC)
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), 10
    )
    assert 'stopped' in shown['message'], shown
    got = [
        await ask(client, full, DOC),
        await ask(client, full + '/delta', {**DOC, 'previousResultId': 's2'}),
        await ask(
            client, 'textDocument/semanticTokens/range', {**DOC, 'range': RANGE}
        ),
    ]
    assert got == [None, None, None], got
    log('client', f'after the owner died: {got}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
