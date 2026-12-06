#!/usr/bin/env python
"""formatting after s2 is gone ($ROUTE_MODE as in preset.py)."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import FMT, URI, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint

MODE = os.environ['ROUTE_MODE']
F = 'textDocument/formatting'


def s2_exited():
    """Whether s2's record ends with its exit line."""
    path = os.path.join(os.environ['ROUTE_REC'], 's2.jsonl')
    if not os.path.exists(path):
        return False
    with open(path, encoding='utf-8') as f:
        return '"exit"' in f.read()


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await open_doc(client)
    if MODE != 'absent':
        # s2 crashes on didSave; wait until rass has seen it exit
        await client.notify(
            'textDocument/didSave', {'textDocument': {'uri': URI}}
        )
        for _ in range(100):
            if s2_exited():
                break
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.3)
    if MODE == 'dead':
        err = await ask(client, F, FMT, error=True)
        assert err['code'] == -32803, err
        assert 's2' in err['message'], err
    elif MODE == 'primary':
        got = await ask(client, F, FMT)
        assert [e['newText'] for e in got] == ['s1'], got
    else:
        for _ in range(2):
            assert await ask(client, F, FMT) is None
    if MODE != 'primary':
        assert F not in methods('s1'), methods('s1')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
