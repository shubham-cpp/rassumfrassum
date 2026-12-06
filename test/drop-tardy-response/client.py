#!/usr/bin/env python
"""Client for drop-tardy-response.  Phase 'init': s2 misses the
initialize timeout, so it is dead: one Warning showMessage and one
Warning logMessage name it, then nothing more arrives.  Phase 'hover':
s2's hover reply comes after the grace; the reply holds s1's block
only, and the tardy reply is dropped."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/rass-tardy/a.py'
SCALE = float(os.environ.get('TIMEOUT_SCALE') or 1)
TIMEOUT = 10 * SCALE
QUIET_S = int(os.environ['RASS_TEST_QUIET_MS']) / 1000


async def init_phase(client):
    await asyncio.wait_for(client.initialize(), timeout=TIMEOUT)
    seen = {}
    for _ in range(2):
        msg = await asyncio.wait_for(client.read_message(), timeout=TIMEOUT)
        method = msg.get('method')
        assert method in ('window/showMessage', 'window/logMessage'), msg
        assert method not in seen, msg
        params = msg['params']
        assert params['type'] == 2, msg
        assert params['message'].startswith('[rass] s2 stopped'), msg
        seen[method] = params['message']
    log('client', f'Warnings: {seen}')


async def hover_phase(client):
    await asyncio.wait_for(client.initialize(), timeout=TIMEOUT)
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': ''}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    req_id = await client.request('textDocument/hover', pos)
    resp = await asyncio.wait_for(client.read_response(req_id), TIMEOUT)
    value = resp['result']['contents']['value']
    assert 'from s1' in value and 'from s2' not in value, resp
    log('client', f'hover: {value!r}')


async def main():
    client = await LspTestEndpoint.create()
    phase = os.environ['RASS_TEST_PHASE']
    await (init_phase if phase == 'init' else hover_phase)(client)
    await asyncio.sleep(QUIET_S)
    await client.assert_no_message_pending(timeout_sec=0.1)
    log('client', 'tardy response dropped')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
