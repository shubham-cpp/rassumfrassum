"""Preset for server-label-dict-entries: one named dict entry, one argv."""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SERVER = os.path.join(_HERE, 'server.py')


def servers():
    return [
        {'name': 'alpha', 'cmd': [sys.executable, _SERVER, '--name', 's1']},
        [sys.executable, _SERVER, '--name', 's2'],
    ]
