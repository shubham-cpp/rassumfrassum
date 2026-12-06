#!/usr/bin/env python
import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import POS, URI, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint

MODE = os.environ.get("ROUTE_MODE")


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities']
    assert caps['codeLensProvider'] == {'x-owner': 's2'}, caps
    await open_doc(client)
    got = await ask(
        client, 'textDocument/codeLens', {'textDocument': {'uri': URI}}
    )
    assert [x['data'] for x in got] == ['s2'], got
    assert 'textDocument/codeLens' not in methods('s1')
    await ask(client, 'textDocument/documentHighlight', POS)
    for s in ('s1', 's2'):
        assert 'textDocument/documentHighlight' in methods(s), (MODE, s)
    await client.byebye()


if __name__ == "__main__":
    asyncio.run(main())
