#!/usr/bin/env python
"""Client for logic-class-equals-flag test: hover's answer is the first argument."""

import sys

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    expected = sys.argv[1]
    client = await LspTestEndpoint.start()
    resp = await client.ask('textDocument/hover', at('file:///tmp/dyn.py'))
    assert resp.get('result', {}).get('contents') == expected, resp
    log('client', f'hover answered {expected!r}')
    await client.byebye()


run_client(main)
