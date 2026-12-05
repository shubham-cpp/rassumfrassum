"""Preset for request-server-deadline: s1 --silent.  RASS_TEST_DIR is
where it writes its record."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..',
    'silent-targets',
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
                '--silent',
                '--record',
                f'{d}/s1.rec',
            ],
        }
    ]
