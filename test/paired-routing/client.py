#!/usr/bin/env python
"""
ONE methods go to the first capable server (SPEC-RA §3): the primary
lacks rename and willSaveWaitUntil, so both reach s2.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

DOC = {'textDocument': {'uri': 'file:///tmp/a.py'}}
POS = {**DOC, 'position': {'line': 0, 'character': 0}}


async def ask(client, method, params):
    return await client.read_response(await client.request(method, params))


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities'] if 'result' in init else init
    caps = caps.get('capabilities', caps)
    assert caps['renameProvider'] is True, caps
    assert caps['textDocumentSync'].get('willSaveWaitUntil') is True, caps

    got = await ask(client, 'textDocument/rename', {**POS, 'newName': 'y'})
    assert got['result'] == {'changes': {'who': 's2'}}, got
    got = await ask(
        client, 'textDocument/willSaveWaitUntil', {**DOC, 'reason': 1}
    )
    assert got['result'][0]['newText'] == 's2', got
    log('client', 'single-server methods reached their owner')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
