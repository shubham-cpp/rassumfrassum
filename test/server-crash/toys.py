#!/usr/bin/env python
"""Preset for server-crash: s1, and s2 crashing after initialized."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    return [
        {'name': 's1', 'cmd': [sys.executable, SERVER, '--name', 's1']},
        {
            'name': 's2',
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                's2',
                '--crash-after-init',
            ],
        },
    ]
