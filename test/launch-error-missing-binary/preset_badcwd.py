"""Preset for launch-error-missing-binary: a server whose cwd is missing."""

import sys


def servers():
    return [
        {'cmd': [sys.executable, '-c', 'pass'], 'cwd': '/nonexistent/rass-cwd'}
    ]
