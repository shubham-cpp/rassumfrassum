"""Preset for crash-report-at-warn: the primary s1 panics, s2 is healthy."""

import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    return [
        toy('s1', SERVER, '--panic'),
        toy('s2', SERVER),
    ]
