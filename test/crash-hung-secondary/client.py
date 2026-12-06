#!/usr/bin/env python
"""Client for crash-hung-secondary: flood didChange until s2's queue
passes HUNG_QUEUE_BYTES.  s2 is a death, not the end of the session:
one Warning naming it, hover from s1, and s2's process is gone."""

import asyncio
import contextlib
import os
import pathlib

from rassumfrassum.test2 import LspTestEndpoint, log, pid_alive

URI = 'file:///tmp/rass-hung/a.py'
CHUNK = 'x' * (64 * 1024)
TOTAL = (16 + 1) * 1024 * 1024
SCALE = float(os.environ.get('TIMEOUT_SCALE') or 1)
TIMEOUT = 120 * SCALE
# At least 3x the reaper's TERM_GRACE_S (0.5 s)
REAP_WAIT = 1.5 * SCALE


async def flood(client):
    with contextlib.suppress(OSError, ConnectionError):
        for v in range(2, 2 + TOTAL // len(CHUNK)):
            await client.notify(
                'textDocument/didChange',
                {
                    'textDocument': {'uri': URI, 'version': v},
                    'contentChanges': [{'text': CHUNK}],
                },
            )
    log('client', 'flood done')


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': ''}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    task = asyncio.create_task(flood(client))
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=TIMEOUT
    )
    assert shown['type'] == 2, shown
    msg = shown['message']
    assert msg.startswith('[rass] s2 stopped (hung'), shown
    await asyncio.wait_for(task, timeout=TIMEOUT)
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    req_id = await client.request('textDocument/hover', pos)
    hover = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    assert hover.get('result'), hover
    await asyncio.sleep(REAP_WAIT)
    d = os.environ['RASS_TEST_DIR']
    pid = int(pathlib.Path(f'{d}/s2.pid').read_text().split()[0])
    assert not pid_alive(pid), f's2 ({pid}) still alive'
    log('client', f'Warning: {msg}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
