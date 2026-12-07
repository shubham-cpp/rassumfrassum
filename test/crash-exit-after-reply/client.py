#!/usr/bin/env python
"""
s2 exits 0 after answering codeAction: both actions arrive, then the
Warning naming s2 with 'exited (rc 0)'; hover still works.
"""

import asyncio

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x\n')
    pos = {'line': 0, 'character': 0}
    acts = await client.ask(
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': {'start': pos, 'end': pos},
            'context': {'diagnostics': []},
        },
        timeout=10,
    )
    titles = sorted(a['title'] for a in acts['result'])
    assert titles == ['s1 fix', 's2 fix'], acts
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    assert shown['type'] == 2, shown
    want = '[rass] s2 stopped (exited (rc 0)); other servers are unaffected.'
    assert shown['message'].startswith(want), shown
    hover = await client.ask(
        'textDocument/hover',
        {'textDocument': {'uri': URI}, 'position': pos},
        timeout=10,
    )
    assert hover.get('result'), hover
    log('client', 'codeAction from both, then the rc 0 Warning; hover works')
    await client.byebye()


run_client(main)
