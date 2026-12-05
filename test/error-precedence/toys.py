"""Preset for error-precedence: s1 and s2, each with scripted errors
for 'textDocument/definition' by line."""

import os
import sys

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    return [
        {
            'name': 's1',
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                's1',
                '--codes=-32802,-32803',
            ],
        },
        {
            'name': 's2',
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                's2',
                '--codes=-32803,-32803',
            ],
        },
    ]
