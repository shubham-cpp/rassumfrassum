"""Preset for log-file run D: a cwd, so launching logs a debug line."""

import os

from presetkit import scenario_file, toy

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    return [toy('s1', scenario_file('toy.py'), cwd=HERE)]
