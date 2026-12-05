#!/usr/bin/env python
"""
s2 crashes on codeAction; s1 answers after a delay.  The reply holds
only s1's action, well before codeAction's 3 s aggregation timer.
"""

import asyncio
import os
import time

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {'line': 0, 'character': 0}
    start = time.monotonic()
    req_id = await client.request(
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': {'start': pos, 'end': pos},
            'context': {'diagnostics': []},
        },
    )
    resp = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    took_ms = (time.monotonic() - start) * 1000
    titles = [a['title'] for a in resp['result']]
    assert titles == ['s1 fix'], resp
    bound = int(os.environ['BOUND_MS'])
    assert took_ms < bound, f'codeAction took {took_ms:.0f} ms, bound {bound}'
    log('client', f'codeAction answered by s1 alone in {took_ms:.0f} ms')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
