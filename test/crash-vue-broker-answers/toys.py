#!/usr/bin/env python
"""Preset for crash-vue-broker-answers: Vue3Logic over s1 (the vue
role, server.py) and s2 (the TypeScript role) with the flags in
$S2_ARGS."""

import os
import sys

from presetkit import scenario_file, toy

from rassumfrassum.presets.vue import Vue3Logic

HERE = os.path.dirname(os.path.abspath(__file__))
S2 = scenario_file('crash-secondary-keeps-session', 'server.py')


def logic_class():
    return Vue3Logic


def servers():
    return [
        {
            'name': 's1',
            'cmd': [sys.executable, os.path.join(HERE, 'server.py')],
        },
        toy('s2', S2, *os.environ['S2_ARGS'].split()),
    ]
