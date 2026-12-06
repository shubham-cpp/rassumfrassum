#!/usr/bin/env python
import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import POS, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint

MODE = os.environ.get("ROUTE_MODE")


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client)
    got = str(await ask(client, 'textDocument/hover', POS))
    assert 's1' in got and 's2' not in got, got
    assert 'textDocument/hover' not in methods('s2'), methods('s2')
    await client.byebye()


if __name__ == "__main__":
    asyncio.run(main())
