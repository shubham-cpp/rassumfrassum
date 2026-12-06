"""Preset for crash-initialize-timeout: s1 answers initialize at once,
s2 only after RASS_TEST_DELAY_MS.  RASS_TEST_DIR is where the servers
write their pids."""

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
    delay = os.environ['RASS_TEST_DELAY_MS']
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
                '--initialize-delay',
                delay,
                '--pid-file',
                f'{d}/s2.pid',
            ],
        },
    ]
