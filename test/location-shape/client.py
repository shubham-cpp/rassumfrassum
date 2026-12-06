#!/usr/bin/env python
"""A client without linkSupport gets Location[] for definition and
references; same range, different URIs are both kept; the same
(uri, range) once.  $PATHS: fanout (s1, s2) or single (s1).  With
$LINKS the client declares definition.linkSupport: definition is
LocationLink[] (a Location up-converted), references stays
Location[]."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

SEL = {'start': {'line': 3, 'character': 4}, 'end': {'line': 3, 'character': 7}}
A = {'uri': 'file:///a.py', 'range': SEL}
B = {'uri': 'file:///b.py', 'range': SEL}
FULL = {
    'start': {'line': 3, 'character': 0},
    'end': {'line': 5, 'character': 0},
}
FANOUT = os.environ['PATHS'] == 'fanout'
LINKS = bool(os.environ.get('LINKS'))


def link(uri, rng=SEL):
    return {'targetUri': uri, 'targetRange': rng, 'targetSelectionRange': SEL}


def want(m, line):
    if not LINKS or m == 'textDocument/references':
        return ([A, B] if FANOUT else [A]) if line == 0 else [A]
    if line == 0:
        return (
            [link(A['uri'], FULL), link(B['uri'])]
            if FANOUT
            else [link(A['uri'], FULL)]
        )
    return [link(A['uri'])]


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
    caps = {'textDocument': {'definition': {'linkSupport': True}}}
    await client.initialize(caps if LINKS else None)
    for m in ('textDocument/definition', 'textDocument/references'):
        for line in (0, 1):
            got = await ask(client, m, line)
            assert got == want(m, line), (m, line, got)
    shape = 'links' if LINKS else 'Location[]'
    log('client', f'{os.environ["PATHS"]}: {shape}, deduped on (uri, range)')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
