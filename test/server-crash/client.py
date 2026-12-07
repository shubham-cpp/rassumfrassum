#!/usr/bin/env python
"""
s2 crashes after initialized; hover is still answered, by s1, and
the user gets one Warning naming s2.
"""

import asyncio

from test2 import LspTestEndpoint, at, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    # Let s2's crash land before asking
    await asyncio.sleep(0.5)
    req_id = await client.request(
        'textDocument/hover',
        at('file:///tmp/x.py'),
    )
    hover = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    assert hover.get('result'), hover
    log('client', 'hover answered after s2 crashed')
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    want = (
        '[rass] s2 stopped (exit code 42); other servers are unaffected. '
        'Restart the language server to bring it back.'
    )
    assert shown == {'type': 2, 'message': want}, shown
    await client.byebye()


run_client(main)
