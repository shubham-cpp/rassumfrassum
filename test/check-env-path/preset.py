"""Preset for check-env-path: its server is on PATH only via bin/."""

import os

path_prepend = [os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin')]


def servers():
    return [{'name': 's1', 'cmd': ['env-path-ls']}]
