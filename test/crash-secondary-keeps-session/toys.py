"""Preset for crash-secondary-keeps-session: s1, and s2 with the extra
toy flags in $S2_ARGS (split on spaces)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    extra = os.environ.get('S2_ARGS', '').split()
    return [
        {'name': 's1', 'cmd': [sys.executable, SERVER, '--name', 's1']},
        {'name': 's2', 'cmd': [sys.executable, SERVER, '--name', 's2', *extra]},
    ]
