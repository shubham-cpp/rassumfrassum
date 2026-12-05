"""Preset for crash-* scenarios: s1 and s2, with the extra flags in
$S1_ARGS and $S2_ARGS (split on spaces)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..', 'crash-secondary-keeps-session', 'server.py')


def servers():
    return [
        {
            'name': name,
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                name,
                *os.environ.get(f'{name.upper()}_ARGS', '').split(),
            ],
        }
        for name in ('s1', 's2')
    ]
