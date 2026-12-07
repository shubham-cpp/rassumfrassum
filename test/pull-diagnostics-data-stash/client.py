#!/usr/bin/env python
"""
A pulled diagnostic's 'data' is stashed by rass and restored when the
diagnostic comes back in a codeAction's context.
"""

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/pull.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x = 1\n')

    items = (
        await client.ask(
            'textDocument/diagnostic', {'textDocument': {'uri': URI}}
        )
    )['result']['items']
    mine = [d for d in items if 's1' in d['message']]
    assert len(mine) == 1, items
    diag = mine[0]
    assert diag.get('data') != {'x': 1}, f'data was not stashed: {diag}'

    actions = (
        await client.ask(
            'textDocument/codeAction',
            {
                'textDocument': {'uri': URI},
                'range': diag['range'],
                'context': {'diagnostics': [diag]},
            },
        )
    )['result']
    titles = [a['title'] for a in actions]
    assert titles == ['restored'], titles
    log('client', 'data restored for the server')
    await client.byebye()


run_client(main)
