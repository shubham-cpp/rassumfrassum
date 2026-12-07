"""Preset for crash-initialize-timeout: s1 answers initialize at once,
s2 only after RASS_TEST_DELAY_MS.  RASS_TEST_DIR is where the servers
write their pids."""

import os

from presetkit import scenario_file, toy

SERVER = scenario_file('hung-server-does-not-block', 'server.py')


def servers():
    d = os.environ['RASS_TEST_DIR']
    delay = os.environ['RASS_TEST_DELAY_MS']
    return [
        toy('s1', SERVER, '--pid-file', f'{d}/s1.pid'),
        toy(
            's2',
            SERVER,
            '--initialize-delay',
            delay,
            '--pid-file',
            f'{d}/s2.pid',
        ),
    ]
