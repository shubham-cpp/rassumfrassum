"""Preset for check-json-stdout-clean: prints at import."""

import os
import sys

print('PRESET-PRINT: this must not reach the JSON')
HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [
        {'name': 's1', 'cmd': [sys.executable, os.path.join(HERE, 'server.py')]}
    ]
