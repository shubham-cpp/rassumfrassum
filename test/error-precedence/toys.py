"""Preset for error-precedence: s1 and s2, each with scripted errors
for 'textDocument/definition' by line."""

import os

from presetkit import toy

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    return [
        toy('s1', SERVER, '--codes=-32802,-32803'),
        toy('s2', SERVER, '--codes=-32803,-32803'),
    ]
