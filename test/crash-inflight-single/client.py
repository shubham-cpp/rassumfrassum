#!/usr/bin/env python
"""
s2, the only definition server, crashes on definition.
"""

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x\n')
    pos = at(URI)
    first = await client.ask('textDocument/definition', pos, timeout=10)
    err = first.get('error')
    assert err and err['code'] == -32803, first
    want = "[rass] s2 exited before answering 'textDocument/definition'"
    assert err['message'] == want, err
    again = await client.ask('textDocument/definition', pos, timeout=10)
    assert 'error' not in again and again['result'] is None, again
    hover = await client.ask('textDocument/hover', pos, timeout=10)
    assert hover.get('result'), hover
    log('client', 'definition failed once, then null; hover works')
    await client.byebye()


run_client(main)
