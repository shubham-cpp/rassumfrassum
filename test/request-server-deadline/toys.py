"""Preset for request-server-deadline: s1 --silent.  RASS_TEST_DIR is
where it writes its record."""

import os

from presetkit import scenario_file, toy

SERVER = scenario_file('silent-targets', 'server.py')


def servers():
    d = os.environ['RASS_TEST_DIR']
    return [toy('s1', SERVER, '--silent', '--record', f'{d}/s1.rec')]
