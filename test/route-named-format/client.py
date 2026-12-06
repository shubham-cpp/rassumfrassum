#!/usr/bin/env python
"""formatting and rangeFormatting come from s3; the advertised
documentFormattingProvider is s3's object."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint

URI = 'file:///tmp/route-named-format.py'
R0 = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 1}}


async def ask(client, method, params):
    req_id = await client.request(method, params)
    resp = await asyncio.wait_for(client.read_response(req_id), 5)
    assert 'error' not in resp, resp
    return resp['result']


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities']
    assert caps['documentFormattingProvider'] == {'x-owner': 's3'}, caps
    assert caps['documentRangeFormattingProvider'] == {'rangesSupport': True}, (
        caps
    )
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    td = {
        'textDocument': {'uri': URI},
        'options': {'tabSize': 4, 'insertSpaces': True},
    }
    got = await ask(client, 'textDocument/formatting', td)
    assert [e['newText'] for e in got] == ['s3'], got
    got = await ask(client, 'textDocument/rangeFormatting', {**td, 'range': R0})
    assert [e['newText'] for e in got] == ['s3'], got
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
