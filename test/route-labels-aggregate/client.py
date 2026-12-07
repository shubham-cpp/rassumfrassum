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
    assert 's1' in got and 's2' in got, got
    assert got.index('s1') < got.index('s2'), got  # rank, not list order
    for s in ('s1', 's2'):
        assert 'textDocument/hover' in methods(s), (s, methods(s))
    assert 's3' not in got and 'textDocument/hover' not in methods('s3')
    await client.byebye()


if __name__ == "__main__":
    asyncio.run(main())
