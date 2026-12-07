#!/usr/bin/env python
"""A frame without Content-Length can't be resynchronized: rass logs it
at error and ends the session as on EOF (SPEC-core-protocol §8.3)."""

import os

from test2 import LspTestEndpoint, log, run_client


async def main():
    client = await LspTestEndpoint.start()
    client.writer.write(b'Content-Type: x\r\n\r\n{}')
    await client.writer.drain()
    await client.wait_eof(int(os.environ['BOUND_MS']) / 1000)
    log('client', 'EOF: ok')


run_client(main)
