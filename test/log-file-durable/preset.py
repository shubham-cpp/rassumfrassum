"""Preset for log-file-durable: s1 and an optional server that is missing."""

import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [
        toy('s1', os.path.join(HERE, 'server.py')),
        {'cmd': ['no-such-ls'], 'optional': True},
    ]
