#!/usr/bin/env python
"""moniker, inlineValue, will*Files and textDocumentContent go to the
servers advertising them, not to the primary; willRenameFiles from two
servers is one WorkspaceEdit."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

POS = {
    'textDocument': {'uri': 'file:///tmp/a.py'},
    'position': {'line': 0, 'character': 0},
}
RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 0, 'character': 1},
}
FILES = {'files': [{'uri': 'file:///tmp/a.py'}]}
RENAMES = {
    'files': [{'oldUri': 'file:///tmp/a.py', 'newUri': 'file:///tmp/b.py'}]
}


async def ask(client, method, params):
    msg = await client.read_response(await client.request(method, params))
    assert 'error' not in msg, msg
    return msg['result']


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    got = await ask(client, 'textDocument/moniker', POS)
    assert got == [{'identifier': 's2'}], got
    got = await ask(
        client,
        'textDocument/inlineValue',
        {
            **POS,
            'range': RANGE,
            'context': {'frameId': 1, 'stoppedLocation': RANGE},
        },
    )
    assert got == [{'text': 's2'}], got
    for method in ('workspace/willCreateFiles', 'workspace/willDeleteFiles'):
        got = await ask(client, method, FILES)
        assert list(got['changes']) == ['file:///tmp/s2.py'], (method, got)
    got = await ask(client, 'workspace/willRenameFiles', RENAMES)
    assert list(got['changes']) == [
        'file:///tmp/s1.py',
        'file:///tmp/s2.py',
    ], got
    got = await ask(
        client, 'workspace/textDocumentContent', {'uri': 'rass:///x'}
    )
    assert got == {'text': 's2'}, got

    log('client', 'every method reached the servers that advertise it')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
