#!/usr/bin/env python
"""--route rename=s1 beats the preset's rename: s2; the preset's other
routes stand; inlayHint (unrouted) keeps its default and reaches both."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import FMT, POS, URI, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client)
    got = await ask(client, 'textDocument/formatting', FMT)
    assert [e['newText'] for e in got] == ['s2'], got
    got = await ask(client, 'textDocument/hover', POS)
    assert got['contents']['value'] == 's2', got
    await ask(client, 'textDocument/rename', {**POS, 'newName': 'y'})
    assert 'textDocument/rename' in methods('s1'), methods('s1')
    assert 'textDocument/rename' not in methods('s2'), methods('s2')
    rng = {'start': POS['position'], 'end': POS['position']}
    got = await ask(
        client,
        'textDocument/inlayHint',
        {'textDocument': {'uri': URI}, 'range': rng},
    )
    assert sorted(h['label'] for h in got) == ['s1', 's2'], got
    for m in ('textDocument/formatting', 'textDocument/hover'):
        assert m not in methods('s1'), methods('s1')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
