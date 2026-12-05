#!/usr/bin/env python
"""Client for sigterm-reaps-groups: initialize, touch READY, then wait
for rass to go away (run.sh signals it)."""

import asyncio
import sys
from pathlib import Path

from rassumfrassum.test2 import LspTestEndpoint, scaled_timeout


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    Path(sys.argv[1]).touch()
    await client.wait_eof(scaled_timeout(20))


if __name__ == '__main__':
    asyncio.run(main())
