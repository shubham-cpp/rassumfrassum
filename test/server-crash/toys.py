#!/usr/bin/env python
"""Preset for server-crash: s1, and s2 crashing after initialized."""

import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, 'server.py')


def servers():
    return [
        toy('s1', SERVER),
        toy('s2', SERVER, '--crash-after-init'),
    ]
