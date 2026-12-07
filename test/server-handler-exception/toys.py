"""Preset for server-handler-exception: one toy server, s1."""

import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [toy('s1', os.path.join(HERE, 'server.py'))]
