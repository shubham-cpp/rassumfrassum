#!/usr/bin/env python
"""The capability is not advertised, formatting gets null and no
server sees it; two hovers and a formatting request add no warning."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import FMT, POS, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities']
    assert 'documentFormattingProvider' not in caps, caps
    await open_doc(client)
    await ask(client, 'textDocument/hover', POS)
    await ask(client, 'textDocument/hover', POS)
    assert await ask(client, 'textDocument/formatting', FMT) is None
    for s in ('s1', 's2'):
        assert 'textDocument/formatting' not in methods(s), (s, methods(s))
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
