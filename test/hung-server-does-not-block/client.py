#!/usr/bin/env python
"""Client for hung-server-does-not-block: s2 stopped reading its stdin;
1 MiB of didChange must not stop s1 from answering hover."""

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/rass-hung/a.py'
CHUNK = 'x' * (16 * 1024)
TOTAL = 1024 * 1024


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI)
    for v in range(2, 2 + TOTAL // len(CHUNK)):
        await client.notify(
            'textDocument/didChange',
            {
                'textDocument': {'uri': URI, 'version': v},
                'contentChanges': [{'text': CHUNK}],
            },
        )
    resp = await client.ask('textDocument/hover', at(URI))
    assert resp.get('result'), f'no hover from s1: {resp}'
    log('client', 'hover answered while s2 is hung')
    resp = await client.ask('shutdown')
    assert 'result' in resp and resp['result'] is None, resp
    await client.notify('exit', {})


run_client(main)
