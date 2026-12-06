#!/usr/bin/env python
"""Hover reaches every server ($WANT: comma-separated labels)."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import POS, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    want = os.environ['WANT'].split(',')
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    assert init['result']['capabilities'].get('hoverProvider'), init
    await open_doc(client)
    got = await ask(client, 'textDocument/hover', POS)
    assert got is not None
    hit = [s for s in ('s1', 's2') if 'textDocument/hover' in methods(s)]
    assert hit == want, (hit, want)
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
