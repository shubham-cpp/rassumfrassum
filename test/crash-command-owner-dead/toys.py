#!/usr/bin/env python
"""Preset for crash-command-owner-dead: s1 (recorded to $S1_RECORD)
and s2, which owns x.fix and crashes on didSave."""

import os

from presetkit import scenario_file, toy

SERVER = scenario_file('crash-secondary-keeps-session', 'server.py')


def servers():
    return [
        toy('s1', SERVER, '--record', os.environ['S1_RECORD']),
        toy(
            's2',
            SERVER,
            '--command',
            'x.fix',
            '--crash-on',
            'textDocument/didSave',
        ),
    ]
