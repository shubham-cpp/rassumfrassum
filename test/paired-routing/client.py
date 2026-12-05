#!/usr/bin/env python
"""
ONE methods go to the first capable server, PAIR follow-ups to their
parent's server with this request's params (SPEC-RA §3).  $MODE picks
the case run.sh set up.
"""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

MODE = os.environ['MODE']
RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 0, 'character': 1},
}


def doc(name='a.py'):
    return {'textDocument': {'uri': f'file:///tmp/{name}'}}


def pos(name='a.py'):
    return {**doc(name), 'position': {'line': 0, 'character': 0}}


async def ask(client, method, params):
    return await client.read_response(await client.request(method, params))


async def who_renames(client, name):
    a = await ask(client, 'textDocument/prepareRename', pos(name))
    b = await ask(client, 'textDocument/rename', {**pos(name), 'newName': 'y'})
    return a['result']['placeholder'], b['result']['changes']['who']


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities'] if 'result' in init else init
    caps = caps.get('capabilities', caps)

    if MODE == 'owner':
        # E-47: the rename server's prepareProvider is advertised
        assert caps['renameProvider'] == {'prepareProvider': True}, caps
        assert caps['textDocumentSync'].get('willSaveWaitUntil'), caps
        assert caps['documentRangeFormattingProvider'] == {
            'rangesSupport': True
        }, caps
        assert await who_renames(client, 'a.py') == ('s2', 's2')
        got = await ask(
            client, 'textDocument/willSaveWaitUntil', {**doc(), 'reason': 1}
        )
        assert got['result'][0]['newText'] == 's2', got
        got = await ask(
            client,
            'textDocument/rangesFormatting',
            {**doc(), 'ranges': [RANGE]},
        )
        assert got['result'][0]['newText'] == 's2', got
        got = await ask(client, 'codeLens/resolve', {'range': RANGE})
        assert got['result']['command']['title'] == 's2', got
    elif MODE == 'noprepare':
        assert caps['renameProvider'] is True, caps
        got = await ask(client, 'textDocument/prepareRename', pos())
        assert 'error' not in got and got['result'] is None, got
    else:
        assert await who_renames(client, 'a.py') == ('s1', 's1')
        assert await who_renames(client, 'b.py') == ('s2', 's2')
    log('client', f'{MODE}: requests reached their owner')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
