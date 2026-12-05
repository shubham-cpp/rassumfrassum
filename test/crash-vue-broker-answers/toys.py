#!/usr/bin/env python
"""Preset for crash-vue-broker-answers: Vue3Logic over s1 (the vue
role, server.py) and s2 (the TypeScript role) with the flags in
$S2_ARGS."""

import os
import sys

from rassumfrassum.presets.vue import Vue3Logic

HERE = os.path.dirname(os.path.abspath(__file__))
S2 = os.path.join(HERE, '..', 'crash-secondary-keeps-session', 'server.py')


def logic_class():
    return Vue3Logic


def servers():
    return [
        {
            'name': 's1',
            'cmd': [sys.executable, os.path.join(HERE, 'server.py')],
        },
        {
            'name': 's2',
            'cmd': [
                sys.executable,
                S2,
                '--name',
                's2',
                *os.environ['S2_ARGS'].split(),
            ],
        },
    ]
