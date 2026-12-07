"""Preset for check-sigint: s1 holds initialize for a minute."""

import os
import sys

from presetkit import scenario_file

SERVER = scenario_file('check-ok', 'server.py')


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
