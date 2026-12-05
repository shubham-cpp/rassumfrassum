#!/usr/bin/env python
"""Preset for crash-notify: s1, and s2 dying on didSave."""

import os
import sys

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    return [
        {'name': 's1', 'cmd': [sys.executable, SERVER, '--name', 's1']},
        {
            'name': 's2',
            'cmd': [sys.executable, SERVER, '--name', 's2', '--die-on-save'],
        },
    ]
