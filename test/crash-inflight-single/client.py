#!/usr/bin/env python
"""
s2, the only definition server, crashes on definition.
"""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/crash.py'


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def main():
    client = await LspTestEndpoint.start()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = at(URI)
    first = await ask(client, 'textDocument/definition', pos)
    err = first.get('error')
    assert err and err['code'] == -32803, first
    want = "[rass] s2 exited before answering 'textDocument/definition'"
    assert err['message'] == want, err
    again = await ask(client, 'textDocument/definition', pos)
    assert 'error' not in again and again['result'] is None, again
    hover = await ask(client, 'textDocument/hover', pos)
    assert hover.get('result'), hover
    log('client', 'definition failed once, then null; hover works')
    await client.byebye()


run_client(main)
