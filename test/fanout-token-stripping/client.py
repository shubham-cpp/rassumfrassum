#!/usr/bin/env python
"""Send a fanned hover and a single-target rename, each with a
partialResultToken and a workDoneToken; run.sh checks what each
server got."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

TOKENS = {'partialResultToken': 'p', 'workDoneToken': 'w'}
POS = {
    'textDocument': {'uri': 'file:///tmp/a.py'},
    'position': {'line': 0, 'character': 0},
}


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    req = await client.request('textDocument/hover', {**POS, **TOKENS})
    got = (await client.read_response(req))['result']
    assert 's1' in got['contents']['value'], got
    assert 's2' in got['contents']['value'], got
    req = await client.request(
        'textDocument/rename', {**POS, **TOKENS, 'newName': 'b'}
    )
    assert (await client.read_response(req))['result'] == {'changes': {}}
    log('client', 'hover fanned out, rename sent to one')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
