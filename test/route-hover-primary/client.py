#!/usr/bin/env python
import asyncio
import os

from routekit import POS, ask, methods, open_doc
from test2 import LspTestEndpoint

MODE = os.environ.get("ROUTE_MODE")


async def main():
    client = await LspTestEndpoint.start()
    await open_doc(client)
    got = str(await ask(client, 'textDocument/hover', POS))
    assert 's1' in got and 's2' not in got, got
    assert 'textDocument/hover' not in methods('s2'), methods('s2')
    await client.byebye()


if __name__ == "__main__":
    asyncio.run(main())
