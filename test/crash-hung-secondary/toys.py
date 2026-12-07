"""Preset for crash-hung-secondary: s1 healthy, s2 stops reading
stdin.  RASS_TEST_DIR is where the servers write their pids."""

import os

from presetkit import scenario_file, toy

SERVER = scenario_file('hung-server-does-not-block', 'server.py')


def servers():
    d = os.environ['RASS_TEST_DIR']
    return [
        toy('s1', SERVER, '--pid-file', f'{d}/s1.pid'),
        toy('s2', SERVER, '--stall-stdin', '--pid-file', f'{d}/s2.pid'),
    ]
