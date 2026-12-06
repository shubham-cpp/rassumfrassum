#!/usr/bin/env python
import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import URI, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint

MODE = os.environ.get("ROUTE_MODE")


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities']
    assert 'inlayHintProvider' not in caps, caps
    await open_doc(client)
    rng = {
        'start': {'line': 0, 'character': 0},
        'end': {'line': 1, 'character': 0},
    }
    got = await ask(
        client,
        'textDocument/inlayHint',
        {'textDocument': {'uri': URI}, 'range': rng},
    )
    assert got == [], got
    for s in ('s1', 's2'):
        assert 'textDocument/inlayHint' not in methods(s), (s, methods(s))
    await client.byebye()


if __name__ == "__main__":
    asyncio.run(main())
