"""Preset for check-kate-profile: one server, s1."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [
        {'name': 's1', 'cmd': [sys.executable, os.path.join(HERE, 'server.py')]}
    ]
