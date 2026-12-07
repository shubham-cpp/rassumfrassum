#!/usr/bin/env python
"""Client for sigterm-reaps-groups: initialize, touch READY, then wait
for rass to go away (run.sh signals it)."""

import sys
from pathlib import Path

from test2 import LspTestEndpoint, run_client, scaled_timeout


async def main():
    client = await LspTestEndpoint.start()
    Path(sys.argv[1]).touch()
    await client.wait_eof(scaled_timeout(20))


run_client(main)
