"""Preset for server-stderr-modes: one server named s1.

RASS_TEST_SERVER_ARGS (space-separated) is appended to its command."""

import os

from presetkit import toy

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    extra = os.environ.get('RASS_TEST_SERVER_ARGS', '').split()
    return [toy('s1', os.path.join(HERE, 'server.py'), *extra)]
