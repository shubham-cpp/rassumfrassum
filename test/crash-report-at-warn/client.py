#!/usr/bin/env python
"""
Test client that expects rass to exit when server crashes.
"""

import sys

from test2 import LspTestEndpoint, log, run_client

from rassumfrassum.json import read_message


async def main():
    """Send initialize and initialized, then expect connection to die."""

    client = await LspTestEndpoint.start()

    # After initialized, one of the servers will crash
    # We expect rass to exit, so we should get EOF
    msg = await read_message(client.reader)
    # The one Error naming the primary (SPEC-crash-isolation §5)
    if (
        msg is not None
        and msg.get('method') == 'window/showMessage'
        and msg['params']['type'] == 1
        and '(primary) stopped' in msg['params']['message']
    ):
        msg = await read_message(client.reader)
    if msg is not None:
        log("client", f"ERROR: Expected EOF but got message: {msg}")
        sys.exit(1)

    log("client", "Got EOF as expected - rass exited after server crash")


run_client(main)
