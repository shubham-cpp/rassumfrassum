"""Preset for server-env-cwd: a dict entry with env and cwd, then a
plain argv entry that inherits both."""

import os
import sys

PY = sys.executable
HERE = os.path.dirname(os.path.abspath(__file__))
TMP = os.environ['RASS_TEST_TMP']


def servers():
    def toy(name):
        return [
            PY,
            os.path.join(HERE, 'server.py'),
            '--name',
            name,
            '--record',
            os.path.join(TMP, f'{name}.jsonl'),
            '--report-env',
            'RASS_T',
            '--report-env',
            'RASS_UNSET',
            '--cwd-file',
            os.path.join(TMP, f'{name}.cwd'),
        ]

    return [
        {
            'name': 's1',
            'cmd': toy('s1'),
            'env': {'RASS_T': 'x', 'RASS_UNSET': None},
            'cwd': os.path.join(TMP, 'work'),
        },
        toy('s2'),
    ]
