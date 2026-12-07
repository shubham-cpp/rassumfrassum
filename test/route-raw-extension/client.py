#!/usr/bin/env python
"""METHOD (argv[1]) reaches s2 only, and s2 answers it."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import URI, ask, methods
from test2 import LspTestEndpoint, run_client

METHOD = os.environ['RAW_METHOD']


async def main():
    client = await LspTestEndpoint.start()
    got = await ask(client, METHOD, {'textDocument': {'uri': URI}})
    assert got == {'from': 's2'}, got
    assert METHOD in methods('s2'), methods('s2')
    assert METHOD not in methods('s1'), methods('s1')
    await client.byebye()


run_client(main)
