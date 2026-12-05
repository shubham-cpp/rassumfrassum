"""Preset for check-logmessage: s1 publishes diagnostics, s2 logs."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    return [
        {
            'name': 's1',
            'cmd': [sys.executable, SERVER, '--name', 'alpha', '--diags'],
        },
        {
            'name': 's2',
            'cmd': [sys.executable, SERVER, '--name', 'beta', '--log'],
        },
    ]
