"""Preset for log-file-durable: s1 and an optional server that is missing."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [
        {
            'name': 's1',
            'cmd': [
                sys.executable,
                os.path.join(HERE, 'server.py'),
                '--name',
                's1',
            ],
        },
        {'cmd': ['no-such-ls'], 'optional': True},
    ]
