#!/usr/bin/env python
"""Client for optional-server-missing: hover reaches the primary."""

import json

from test2 import LspTestEndpoint, at, run_client


async def main():
    client = await LspTestEndpoint.start()
    resp = await client.ask('textDocument/hover', at('file:///tmp/opt.py'))
    assert 's1' in json.dumps(resp.get('result')), resp
    await client.byebye()


run_client(main)
