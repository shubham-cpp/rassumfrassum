"""Preset for log-file-durable: s1 and an optional server that is missing."""

from presetkit import scenario_file, toy


def servers():
    return [
        toy('s1', scenario_file('toy.py')),
        {'cmd': ['no-such-ls'], 'optional': True},
    ]
