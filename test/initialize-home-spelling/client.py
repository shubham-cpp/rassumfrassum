#!/usr/bin/env python
"""Client for initialize-home-spelling: send a root, root path and
folders spelled through realpath($HOME); the server must see them
spelled under $HOME (SPEC-core-protocol §2.8)."""

import os
from pathlib import Path

from test2 import LspTestEndpoint, run_client

HOME = os.environ['HOME']
REAL = os.environ['REAL_HOME']


async def main():
    client = await LspTestEndpoint.create()
    proj = Path(REAL, 'proj')
    reply = await client.ask(
        'initialize',
        {
            'processId': os.getpid(),
            'rootUri': proj.as_uri(),
            'rootPath': str(proj),
            'workspaceFolders': [
                {'uri': proj.as_uri(), 'name': 'proj'},
                {'uri': 'file:///opt/elsewhere', 'name': 'other'},
            ],
            'capabilities': {},
        },
    )
    got = reply['result']['capabilities']['experimental']['got']
    want = Path(HOME, 'proj')
    assert got['rootUri'] == want.as_uri(), got
    assert got['rootPath'] == str(want), got
    assert got['folders'] == [want.as_uri(), 'file:///opt/elsewhere'], got
    await client.notify('initialized', {})
    await client.byebye()


run_client(main)
