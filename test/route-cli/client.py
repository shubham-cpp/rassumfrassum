#!/usr/bin/env python
"""formatting reaches the second server (label from $ROUTE_LABEL2)."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import FMT, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client)
    got = await ask(client, 'textDocument/formatting', FMT)
    assert [e['newText'] for e in got] == ['s2'], got
    assert 'textDocument/formatting' not in methods('s1'), methods('s1')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
