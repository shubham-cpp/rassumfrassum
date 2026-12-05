"""Preset for optional-server-missing: two optional servers cannot start.

Labels carry the launch index, so s3 is python3#3 (say) whatever is
dropped before it."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    return [
        [sys.executable, SERVER, '--name', 's1'],
        {'cmd': ['no-such-ls'], 'optional': True},
        {
            'cmd': [sys.executable, SERVER, '--name', 's2'],
            'cwd': '/nonexistent/rass-cwd',
            'optional': True,
        },
        [sys.executable, SERVER, '--name', 's3'],
    ]
