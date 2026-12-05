"""Preset for check-crash: s2 crashes on initialized, leaving a grandchild."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    pids = os.environ['CHECK_CRASH_PID_FILE']
    return [
        {'name': 's1', 'cmd': [sys.executable, SERVER, '--name', 'alpha']},
        {
            'name': 's2',
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                'beta',
                '--marker',
                'MARKER-STDERR',
                '--spawn-grandchild',
                '--pid-file',
                pids,
                '--crash-on',
                'initialized',
            ],
        },
    ]
