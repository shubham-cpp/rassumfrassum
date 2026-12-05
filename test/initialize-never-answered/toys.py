"""Preset for initialize-never-answered.  RASS_TEST_CASE picks the
servers: 'single' (s1 silent), 'primary' (s1 silent, s2 healthy) or
'both' (s1 and s2 silent).  A silent server holds its initialize
reply for 10 minutes.  RASS_TEST_DIR is where they write their pids."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..',
    'silent-targets',
    'server.py',
)


def server(name, silent):
    d = os.environ['RASS_TEST_DIR']
    cmd = [PY, SERVER, '--name', name, '--pid-file', f'{d}/{name}.pid']
    if silent:
        cmd += ['--initialize-delay', '600000']
    return {'name': name, 'cmd': cmd}


def servers():
    case = os.environ['RASS_TEST_CASE']
    if case == 'single':
        return [server('s1', True)]
    return [server('s1', True), server('s2', case == 'both')]
