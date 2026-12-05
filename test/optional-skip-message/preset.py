"""Preset for optional-skip-message: s1, plus an optional server whose
binary is missing."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..', 'optional-server-missing', 'server.py')


def servers():
    return [
        {'name': 's1', 'cmd': [sys.executable, SERVER, '--name', 's1']},
        {'name': 'linter', 'cmd': ['no-such-rass-linter'], 'optional': True},
    ]
