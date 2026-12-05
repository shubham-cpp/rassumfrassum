"""Preset for silent-targets: s1 and s2 both --silent.
RASS_TEST_DIR is where they write their records."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    d = os.environ['RASS_TEST_DIR']
    return [
        {
            'name': name,
            'cmd': [
                PY,
                SERVER,
                '--name',
                name,
                '--silent',
                '--record',
                f'{d}/{name}.rec',
            ],
        }
        for name in ('s1', 's2')
    ]
