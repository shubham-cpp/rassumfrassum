"""Preset for check-config-sections: one server, s1, recording to
$CHECK_CS_RECORD."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def servers():
    record = os.environ['CHECK_CS_RECORD']
    cmd = [sys.executable, os.path.join(HERE, 'server.py'), '--record', record]
    return [{'name': 's1', 'cmd': cmd}]
