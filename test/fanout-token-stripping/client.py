#!/usr/bin/env python
"""Send a fanned hover and a single-target rename, each with a
partialResultToken and a workDoneToken; run.sh checks what each
server got."""

from test2 import LspTestEndpoint, at, log, run_client

TOKENS = {'partialResultToken': 'p', 'workDoneToken': 'w'}
POS = at('file:///tmp/a.py')


async def main():
    client = await LspTestEndpoint.start()
    got = (await client.ask('textDocument/hover', {**POS, **TOKENS}))['result']
    assert 's1' in got['contents']['value'], got
    assert 's2' in got['contents']['value'], got
    assert (
        await client.ask(
            'textDocument/rename', {**POS, **TOKENS, 'newName': 'b'}
        )
    )['result'] == {'changes': {}}
    log('client', 'hover fanned out, rename sent to one')
    await client.byebye()


run_client(main)
