#!/usr/bin/env python
"""
s2, the only definition server, crashes on definition.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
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


if __name__ == '__main__':
    asyncio.run(main())
