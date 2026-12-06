#!/usr/bin/env python
"""Client for crash-initialize-timeout: s2 misses the initialize
timeout, so it is dead.  initialize is answered from s1 alone, one
Warning names s2, s2's process is gone, and hover still works."""

import asyncio
import os
import pathlib

from rassumfrassum.test2 import LspTestEndpoint, log, pid_alive

URI = 'file:///tmp/rass-init-timeout/a.py'
SCALE = float(os.environ.get('TIMEOUT_SCALE') or 1)
TIMEOUT = 10 * SCALE
# At least 3x the reaper's TERM_GRACE_S (0.5 s)
REAP_WAIT = 1.5 * SCALE


async def main():
    client = await LspTestEndpoint.create()
    resp = await asyncio.wait_for(client.initialize(), timeout=TIMEOUT)
    info = resp['result'].get('serverInfo', {})
    assert 's2' not in info.get('name', ''), info
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=TIMEOUT
    )
    assert shown['type'] == 2, shown
    msg = shown['message']
    assert msg.startswith('[rass] s2 stopped (initialize timed out)'), shown
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': ''}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    req_id = await client.request('textDocument/hover', pos)
    hover = await asyncio.wait_for(client.read_response(req_id), TIMEOUT)
    assert hover.get('result'), hover
    await asyncio.sleep(REAP_WAIT)
    d = os.environ['RASS_TEST_DIR']
    pid = int(pathlib.Path(f'{d}/s2.pid').read_text().split()[0])
    assert not pid_alive(pid), f's2 ({pid}) still alive'
    log('client', f'Warning: {msg}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
