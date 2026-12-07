#!/usr/bin/env python
"""
s2 crashes on didChange: the session goes on with s1 (SPEC-CI §1, §2).
"""

from test2 import LspTestEndpoint, at, log, run_client

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x\n')
    await client.did_change(URI, 2, 'y\n')
    pos = at(URI)
    hover = await client.ask('textDocument/hover', pos, timeout=10)
    assert hover.get('result'), hover
    rng = {'start': pos['position'], 'end': pos['position']}
    acts = await client.ask(
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': rng,
            'context': {'diagnostics': []},
        },
        timeout=10,
    )
    titles = [a['title'] for a in acts['result']]
    assert titles == ['s1 fix'], titles
    log('client', 'hover and codeAction answered from s1')
    await client.byebye()


run_client(main)
