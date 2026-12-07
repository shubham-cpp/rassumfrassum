#!/usr/bin/env python
"""
A capability advertised as false is not support: requests skip that
server.  A capability advertised as {} is support.
"""

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/capfalse.py'
POS = at(URI)


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x = 1\n')

    result = (await client.ask('textDocument/rename', {**POS, 'newName': 'y'}))[
        'result'
    ]
    assert URI in result['changes'], result
    log('client', 'rename answered by s2')

    result = (await client.ask('textDocument/definition', POS))['result']
    assert [loc['uri'] for loc in result] == [URI], result
    log('client', 'definition answered by s2')

    titles = [
        a['title']
        for a in (
            await client.ask(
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
        )['result']
    ]
    assert 'action from s2' in titles, titles
    log('client', 'codeAction reached s2')
    await client.byebye()


run_client(main)
