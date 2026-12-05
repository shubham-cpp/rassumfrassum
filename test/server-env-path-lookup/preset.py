"""Preset for server-env-path-lookup: 'fake-ls' is only on the entry's
own PATH, which the launcher must search."""

import os
import sys

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin')


def servers():
    return [
        {
            'cmd': ['fake-ls', '--stdio'],
            'env': {
                'PATH': BIN + os.pathsep + os.environ.get('PATH', ''),
                'RASS_FAKE_PY': sys.executable,
            },
        }
    ]
