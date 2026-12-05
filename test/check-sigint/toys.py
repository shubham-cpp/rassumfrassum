"""Preset for check-sigint: s1 holds initialize for a minute."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..', 'check-ok', 'server.py')


def servers():
    return [
        {
            'name': 's1',
            'cmd': [
                sys.executable,
                SERVER,
                '--spawn-grandchild',
                '--pid-file',
                os.environ['CHECK_SIGINT_PID_FILE'],
                '--initialize-delay',
                '60000',
            ],
        },
    ]
