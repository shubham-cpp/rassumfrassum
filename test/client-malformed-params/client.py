#!/usr/bin/env python
"""A client message that makes a hook raise (didOpen without
textDocument) is dropped; the dispatcher goes on (SPEC-core-protocol
§8.4)."""

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    await client.notify('textDocument/didOpen', {})
    resp = await client.ask(
        'textDocument/hover', at('file:///tmp/rass-malformed/a.py'), timeout=30
    )
    assert 'result' in resp, resp
    log('client', 'ok')
    await client.byebye()


run_client(main)
