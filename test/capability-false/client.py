#!/usr/bin/env python
"""
A capability advertised as false is not support: requests skip that
server.  A capability advertised as {} is support.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/capfalse.py'
POS = {'textDocument': {'uri': URI}, 'position': {'line': 0, 'character': 0}}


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
        'textDocument/rename', {**POS, 'newName': 'y'}
    )
    result = (await client.read_response(req_id))['result']
    assert URI in result['changes'], result
    log('client', 'rename answered by s2')

    req_id = await client.request('textDocument/definition', POS)
    result = (await client.read_response(req_id))['result']
    assert [loc['uri'] for loc in result] == [URI], result
    log('client', 'definition answered by s2')

    req_id = await client.request(
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': {
                'start': POS['position'],
                'end': POS['position'],
            },
            'context': {'diagnostics': []},
        },
    )
    titles = [
        a['title'] for a in (await client.read_response(req_id))['result']
    ]
    assert 'action from s2' in titles, titles
    log('client', 'codeAction reached s2')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
