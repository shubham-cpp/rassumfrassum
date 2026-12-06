"""Preset for crash-hung-secondary: s1 healthy, s2 stops reading
stdin.  RASS_TEST_DIR is where the servers write their pids."""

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
            'cmd': [PY, SERVER, '--name', 's1', '--pid-file', f'{d}/s1.pid'],
        },
        {
            'name': 's2',
            'cmd': [
                PY,
                SERVER,
                '--name',
                's2',
                '--stall-stdin',
                '--pid-file',
                f'{d}/s2.pid',
            ],
        },
    ]
