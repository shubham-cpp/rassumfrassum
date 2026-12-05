"""Preset for log-file run D: a cwd, so launching logs a debug line."""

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
            'cwd': HERE,
        }
    ]
