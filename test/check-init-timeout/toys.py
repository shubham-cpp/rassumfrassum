"""Preset for check-init-timeout.  CHECK_IT_MODE picks the bad server:
slow2 (s2 answers initialize late), err2 (s2 answers it with an error),
slow1 (the primary s1 answers it very late)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')
MODE = os.environ['CHECK_IT_MODE']
PIDS = os.environ['CHECK_IT_PID_FILE']


def _cmd(name, *extra):
    return [
        sys.executable,
        SERVER,
        '--name',
        name,
        '--pid-file',
        f'{PIDS}.{name}',
        *extra,
    ]


def servers():
    s1, s2 = _cmd('alpha', '--lsp-exit'), _cmd('beta', '--lsp-exit')
    if MODE == 'slow2':
        s2 += ['--initialize-delay', '3000']
    elif MODE == 'err2':
        s2.append('--init-error')
    elif MODE == 'slow1':
        s1 += ['--initialize-delay', '60000']
    return [{'name': 's1', 'cmd': s1}, {'name': 's2', 'cmd': s2}]
