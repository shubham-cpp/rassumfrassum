"""Preset for hung-server-fatal: s1, the primary, stops reading stdin.
RASS_TEST_DIR is where the servers write their pids."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..',
    'hung-server-does-not-block',
    'server.py',
)


def servers():
    d = os.environ['RASS_TEST_DIR']
    return [
        {
            'name': 's1',
            'cmd': [
                PY,
                SERVER,
                '--name',
                's1',
                '--stall-stdin',
                '--pid-file',
                f'{d}/s1.pid',
            ],
        },
        {
            'name': 's2',
            'cmd': [PY, SERVER, '--name', 's2', '--pid-file', f'{d}/s2.pid'],
        },
    ]
