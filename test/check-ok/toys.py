"""Preset for check-ok: two toy servers with different serverInfo."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def _cmd(name):
    cmd = [sys.executable, SERVER, '--name', name, '--lsp-exit']
    if rec := os.environ.get('CHECK_OK_RECORD_DIR'):
        cmd += ['--record', os.path.join(rec, f'{name}.jsonl')]
    if name == 'beta' and os.environ.get('CHECK_OK_NO_SERVER_INFO'):
        cmd.append('--no-server-info')
    return cmd


def servers():
    return [
        {'name': 's1', 'cmd': _cmd('alpha')},
        {'name': 's2', 'cmd': _cmd('beta')},
    ]
