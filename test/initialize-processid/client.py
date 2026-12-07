#!/usr/bin/env python
"""Client for initialize-processid: send our own pid as processId; the
server must see rass's instead (SPEC-core-protocol §2.7)."""

import os

from test2 import LspTestEndpoint, run_client


async def main():
    client = await LspTestEndpoint.create()
    reply = await client.ask(
        'initialize',
        {'processId': os.getpid(), 'rootUri': None, 'capabilities': {}},
    )
    exp = reply['result']['capabilities'].get('experimental', {})
    assert exp.get('processIdIsParent') is True, reply
    await client.notify('initialized', {})
    await client.byebye()


run_client(main)
