"""Preset for drop-tardy-response.  RASS_TEST_PHASE 'init': s2
answers initialize after RASS_TEST_DELAY_MS.  'hover': s2 answers
hover after RASS_TEST_DELAY_MS."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    delay = os.environ['RASS_TEST_DELAY_MS']
    flag = {'init': '--initialize-delay', 'hover': '--hover-delay'}
    s2 = [
        PY,
        SERVER,
        '--name',
        's2',
        flag[os.environ['RASS_TEST_PHASE']],
        delay,
    ]
    return [
        {'name': 's1', 'cmd': [PY, SERVER, '--name', 's1']},
        {'name': 's2', 'cmd': s2},
    ]
