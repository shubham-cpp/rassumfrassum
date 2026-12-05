#!/usr/bin/env python
"""
Class-made fan-outs follow the one merge rule (SPEC-RA §1, R7):
foldingRange (merge 'first') gives s1's list only, an extension
method (no row) the generic deduped concatenation.  A single
target's error reaches the client byte-identical.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

DOC = {'textDocument': {'uri': 'file:///tmp/a.py'}}


async def ask(client, method, params):
    return await client.read_response(await client.request(method, params))


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()

    got = await ask(client, 'textDocument/foldingRange', DOC)
    assert got['result'] == [{'startLine': 0, 'endLine': 1}], got

    got = await ask(client, 'x/list', {})
    assert got['result'] == [1, {'a': 1}, 2], got

    # A single target's error is forwarded byte-identical (E-27)
    got = await ask(client, 'x/err', {})
    want = {'code': -32001, 'message': 'boom', 'data': {'k': [1, None]}}
    assert got.get('error') == want, got

    # Every target errored: one error, int code
    got = await ask(client, 'x/allerr', {})
    assert isinstance(got.get('error', {}).get('code'), int), got
    assert 'result' not in got, got

    got = await ask(
        client,
        'textDocument/hover',
        {**DOC, 'position': {'line': 0, 'character': 0}},
    )
    assert got.get('result'), got
    log('client', 'list fan-outs merged, hover answered')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
