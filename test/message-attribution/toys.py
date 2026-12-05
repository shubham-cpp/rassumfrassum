"""Preset for message-attribution.  RASS_TEST_ATTR picks the servers:
'two' (s1, s2), 'one' (s1), 'optional' (s1 plus a missing optional)."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def toy(name):
    return {'name': name, 'cmd': [PY, SERVER, '--name', name]}


def servers():
    mode = os.environ.get('RASS_TEST_ATTR', 'two')
    if mode == 'two':
        return [toy('s1'), toy('s2')]
    if mode == 'one':
        return [toy('s1')]
    return [
        toy('s1'),
        {'name': 'gone', 'cmd': ['no-such-ls-rass'], 'optional': True},
    ]
