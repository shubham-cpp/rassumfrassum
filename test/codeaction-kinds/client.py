#!/usr/bin/env python
"""codeAction with `only` reaches the kind's targets only, and not a
target whose advertised codeActionKinds miss `only` (SC 6, request)."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import R0, URI, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint

CA = 'textDocument/codeAction'


def params(only=None):
    ctx = {'diagnostics': []}
    if only is not None:
        ctx['only'] = only
    return {'textDocument': {'uri': URI}, 'range': R0, 'context': ctx}


def calls():
    return [methods(s).count(CA) for s in ('s1', 's2', 's3', 's4')]


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client)
    # Request side: only source.organizeImports -> s2; s3 is a target
    # of 'source' but advertises only quickfix
    await ask(client, CA, params(['source.organizeImports']))
    assert calls() == [0, 1, 0, 0], calls()
    # A kind no key covers: T('*') is RA's default (every candidate),
    # still overlap-filtered: only s4 (no advertised kinds) is left
    await ask(client, CA, params(['refactor']))
    assert calls() == [0, 1, 0, 1], calls()
    await ask(client, CA, params(['quickfix']))
    assert calls() == [1, 2, 1, 2], calls()
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
