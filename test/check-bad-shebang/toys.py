"""Preset for check-bad-shebang: s2's interpreter is not on PATH.

CHECK_BS_RUN=1: bin/bad-interp-ls needs rass-check-no-such-interp.
CHECK_BS_RUN=2: bin/abs-python-ls (absolute path) needs python3, and
run.sh's --path leaves it out.
"""

import os
import sys

from presetkit import scenario_file

HERE = os.path.dirname(os.path.abspath(__file__))
TOY = [sys.executable, scenario_file('check-ok', 'server.py')]
LS = {'1': 'bad-interp-ls', '2': 'abs-python-ls'}[os.environ['CHECK_BS_RUN']]


def servers():
    return [
        {'name': 's1', 'cmd': TOY},
        {'name': 's2', 'cmd': [os.path.join(HERE, 'bin', LS)]},
    ]
