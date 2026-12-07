#!/usr/bin/env python
"""Client for kate-profile-sigterm: Kate's ending (id-less 'shutdown',
then 'exit'), touch SENT, then wait for rass to go away."""

import sys
from pathlib import Path

from test2 import LspTestEndpoint, run_client, scaled_timeout


async def main():
    client = await LspTestEndpoint.start()
    await client.send_raw({'jsonrpc': '2.0', 'method': 'shutdown'})
    await client.send_raw({'jsonrpc': '2.0', 'method': 'exit'})
    Path(sys.argv[1]).touch()
    await client.wait_eof(scaled_timeout(20))


run_client(main)
