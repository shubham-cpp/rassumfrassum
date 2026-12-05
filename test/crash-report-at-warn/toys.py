"""Preset for crash-report-at-warn: the primary s1 panics, s2 is healthy."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    return [
        {
            'name': 's1',
            'cmd': [sys.executable, SERVER, '--name', 's1', '--panic'],
        },
        {'name': 's2', 'cmd': [sys.executable, SERVER, '--name', 's2']},
    ]
