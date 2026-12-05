#!/usr/bin/env python
"""Preset for crash-command-owner-dead: s1 (recorded to $S1_RECORD)
and s2, which owns x.fix and crashes on didSave."""

import os
import sys

SERVER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..',
    'crash-secondary-keeps-session',
    'server.py',
)


def servers():
    return [
        {
            'name': 's1',
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                's1',
                '--record',
                os.environ['S1_RECORD'],
            ],
        },
        {
            'name': 's2',
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                's2',
                '--command',
                'x.fix',
                '--crash-on',
                'textDocument/didSave',
            ],
        },
    ]
