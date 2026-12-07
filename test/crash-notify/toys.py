#!/usr/bin/env python
"""Preset for crash-notify: s1, and s2 dying on didSave."""

import os

from presetkit import toy

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'server.py')


def servers():
    return [
        toy('s1', SERVER),
        toy('s2', SERVER, '--die-on-save'),
    ]
