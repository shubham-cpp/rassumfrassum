"""Preset for initialize-late-primary: s1, the primary, answers
initialize after RASS_TEST_DELAY_MS; s2 at once.  RASS_TEST_DIR is
where the servers write their pids."""

import os
import sys

PY = sys.executable
SERVER = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    '..',
    'hung-server-does-not-block',
    'server.py',
)


def server(name, delay):
    d = os.environ['RASS_TEST_DIR']
    cmd = [PY, SERVER, '--name', name, '--pid-file', f'{d}/{name}.pid']
    cmd += ['--initialize-delay', delay]
    return {'name': name, 'cmd': cmd}


def servers():
    return [server('s1', os.environ['RASS_TEST_DELAY_MS']), server('s2', '0')]
