"""Preset for progress-token-namespacing: s1 and s2, recording to
RASS_TEST_DIR."""

import os
import sys

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    d = os.environ['RASS_TEST_DIR']
    return [
        {
            'name': n,
            'cmd': [
                sys.executable,
                SERVER,
                '--name',
                n,
                '--record',
                f'{d}/{n}.rec',
            ],
        }
        for n in ('s1', 's2')
    ]
