"""Preset for optional-skip-message: s1, plus an optional server whose
binary is missing."""

from presetkit import scenario_file, toy

SERVER = scenario_file('optional-server-missing', 'server.py')


def servers():
    return [
        toy('s1', SERVER),
        {'name': 'linter', 'cmd': ['no-such-rass-linter'], 'optional': True},
    ]
