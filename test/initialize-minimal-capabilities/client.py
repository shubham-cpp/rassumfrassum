#!/usr/bin/env python
"""
Test initialize with an empty capabilities object (#60).

Every field of ClientCapabilities is optional, but rass read
capabilities.textDocument unconditionally and never answered.
"""

import os

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.create()

    response = await client.ask(
        'initialize',
        {
            'processId': None,
            'rootUri': f'file://{os.getcwd()}',
            'capabilities': {},
        },
        timeout=5,
    )
    assert 'result' in response, f"Expected a result, got: {response}"
    await client.notify('initialized', {})

    log('client', 'All assertions passed')
    await client.byebye()


run_client(main)
