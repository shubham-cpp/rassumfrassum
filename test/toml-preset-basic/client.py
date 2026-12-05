#!/usr/bin/env python
"""A session through a TOML preset: both servers answer."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    name = init['result']['serverInfo']['name']
    assert name == 's1+s2', name
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': 'file:///tmp/a.py',
                'languageId': 'python',
                'version': 1,
                'text': 'x = 1\n',
            }
        },
    )
    rid = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/a.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    reply = await client.read_response(rid)
    text = str(reply['result'])
    assert 'from s1' in text and 'from s2' in text, reply
    log('client', f'hover merged: {text}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
