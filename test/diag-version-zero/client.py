#!/usr/bin/env python
"""The first diagnostics the client sees are the current version's."""

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/a.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x = 1\n')
    got = await client.read_notification('textDocument/publishDiagnostics')
    assert [d['message'] for d in got['diagnostics']] == ['fresh'], got
    log('client', 'version 0 diagnostics dropped as stale')
    await client.byebye()


run_client(main)
