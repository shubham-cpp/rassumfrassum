#!/usr/bin/env python
"""A client without linkSupport gets Location[] for definition and
references; same range, different URIs are both kept; the same
(uri, range) once.  $PATHS: fanout (s1, s2) or single (s1)."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

SEL = {'start': {'line': 3, 'character': 4}, 'end': {'line': 3, 'character': 7}}
A = {'uri': 'file:///a.py', 'range': SEL}
B = {'uri': 'file:///b.py', 'range': SEL}
FANOUT = os.environ['PATHS'] == 'fanout'


async def ask(client, method, line):
    params = {
        'textDocument': {'uri': 'file:///x.py'},
        'position': {'line': line, 'character': 0},
    }
    if method == 'textDocument/references':
        params['context'] = {'includeDeclaration': True}
    resp = await client.read_response(await client.request(method, params))
    return resp['result']


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    for m in ('textDocument/definition', 'textDocument/references'):
        got = await ask(client, m, 0)
        assert got == ([A, B] if FANOUT else [A]), (m, got)
        got = await ask(client, m, 1)
        assert got == [A], (m, got)
    log('client', f'{os.environ["PATHS"]}: Location[], deduped on (uri, range)')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
