#!/usr/bin/env python
"""Client for hung-server-fatal: write HUNG_QUEUE_BYTES + 1 MiB of
didChange from a background task, and wait for rass to hang up."""

import asyncio
import contextlib
import os

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/rass-hung/a.py'
CHUNK = 'x' * (64 * 1024)
TOTAL = (16 + 1) * 1024 * 1024
TIMEOUT = 120 * float(os.environ.get('TIMEOUT_SCALE') or 1)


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
    client = await LspTestEndpoint.start()
    await client.did_open(URI)
    task = asyncio.create_task(flood(client))
    # rass gives up on s1 and ends the session: we see EOF
    while True:
        try:
            await client.read_message(timeout_sec=TIMEOUT)
        except (EOFError, ConnectionError, asyncio.IncompleteReadError):
            break
    log('client', 'rass hung up')
    task.cancel()


run_client(main)
