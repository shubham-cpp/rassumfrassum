"""Preset for log-file run D: a cwd, so launching logs a debug line."""

import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [toy('s1', os.path.join(HERE, 'server.py'), cwd=HERE)]
