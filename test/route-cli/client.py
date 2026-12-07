#!/usr/bin/env python
"""formatting reaches the second server (label from $ROUTE_LABEL2)."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import FMT, ask, methods, open_doc
from test2 import LspTestEndpoint, run_client


async def main():
    client = await LspTestEndpoint.start()
    await open_doc(client)
    got = await ask(client, 'textDocument/formatting', FMT)
    assert [e['newText'] for e in got] == ['s2'], got
    assert 'textDocument/formatting' not in methods('s1'), methods('s1')
    await client.byebye()


run_client(main)
