"""Preset for check-missing-binary.  CHECK_MB_RUN picks the failure:

1  secondary s2 is not on PATH
2  primary s1 is not on PATH
3  secondary s2 is not executable
4  secondary s2's cwd does not exist
"""

import os
import sys

from presetkit import scenario_file

HERE = os.path.dirname(os.path.abspath(__file__))
TOY = [sys.executable, scenario_file('check-ok', 'server.py')]
MISSING = ['rass-check-no-such-ls']

run = os.environ['CHECK_MB_RUN']


def servers():
    s1 = {'name': 's1', 'cmd': MISSING if run == '2' else TOY}
    s2 = {'name': 's2', 'cmd': TOY}
    if run == '1':
        s2['cmd'] = MISSING
    elif run == '3':
        s2['cmd'] = [os.path.join(HERE, 'bin', 'noexec-ls')]
    elif run == '4':
        s2['cwd'] = os.path.join(HERE, 'no-such-dir')
    return [s1, s2]
