"""Preset for server-stderr-modes: one server named s1.

RASS_TEST_SERVER_ARGS (space-separated) is appended to its command."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    extra = os.environ.get('RASS_TEST_SERVER_ARGS', '').split()
    return [
        {
            'name': 's1',
            'cmd': [
                sys.executable,
                os.path.join(HERE, 'server.py'),
                '--name',
                's1',
                *extra,
            ],
        }
    ]
