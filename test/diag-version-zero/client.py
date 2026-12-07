#!/usr/bin/env python
"""The first diagnostics the client sees are the current version's."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/a.py'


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
    got = await client.read_notification('textDocument/publishDiagnostics')
    assert [d['message'] for d in got['diagnostics']] == ['fresh'], got
    log('client', 'version 0 diagnostics dropped as stale')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
