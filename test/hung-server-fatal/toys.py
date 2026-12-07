"""Preset for hung-server-fatal: s1, the primary, stops reading stdin.
RASS_TEST_DIR is where the servers write their pids."""

import os

from presetkit import scenario_file, toy

SERVER = scenario_file('hung-server-does-not-block', 'server.py')


def servers():
    d = os.environ['RASS_TEST_DIR']
    return [
        toy('s1', SERVER, '--stall-stdin', '--pid-file', f'{d}/s1.pid'),
        toy('s2', SERVER, '--pid-file', f'{d}/s2.pid'),
    ]
