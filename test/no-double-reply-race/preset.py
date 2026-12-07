"""Preset for no-double-reply-race: two toy servers, and a logic class
whose process_request yields before the second target's write, so the
first target's reply arrives while the request is still dispatching."""

import asyncio
import os
import sys

from rassumfrassum.frassum import LspLogic
from rassumfrassum.test2 import scaled_timeout

here = os.path.dirname(os.path.abspath(__file__))


def servers():
    server = os.path.join(here, 'server.py')
    return [
        [sys.executable, server, '--name', 's1'],
        [sys.executable, server, '--name', 's2'],
    ]


class SlowDispatch(LspLogic):
    async def process_request(self, method, params, server):
        out = await super().process_request(method, params, server)
        if method == 'textDocument/hover' and server is not self.targets[0]:
            # Stands in for a paused client drain: s1 answers meanwhile
            await asyncio.sleep(scaled_timeout(0.5))
        return out

    def get_aggregation_timeout_ms(self, method):
        # Short, so a second answer would come within the client's wait
        if method == 'textDocument/hover':
            return int(scaled_timeout(400))
        return super().get_aggregation_timeout_ms(method)


def logic_class():
    return SlowDispatch
