#!/usr/bin/env python
"""
A pulled diagnostic's 'data' is stashed by rass and restored when the
diagnostic comes back in a codeAction's context.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/pull.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'languageId': 'python',
                'version': 1,
                'text': 'x = 1\n',
            }
        },
    )

    req_id = await client.request(
        'textDocument/diagnostic', {'textDocument': {'uri': URI}}
    )
    items = (await client.read_response(req_id))['result']['items']
    mine = [d for d in items if 's1' in d['message']]
    assert len(mine) == 1, items
    diag = mine[0]
    assert diag.get('data') != {'x': 1}, f'data was not stashed: {diag}'

    req_id = await client.request(
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': diag['range'],
            'context': {'diagnostics': [diag]},
        },
    )
    actions = (await client.read_response(req_id))['result']
    titles = [a['title'] for a in actions]
    assert titles == ['restored'], titles
    log('client', 'data restored for the server')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
