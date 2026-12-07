"""Helpers for the scenarios' Python presets (imported inside rass,
which finds this directory on env.sh's PYTHONPATH)."""

import os
import sys

TEST = os.path.dirname(os.path.abspath(__file__))


def scenario_file(*parts: str) -> str:
    """The path of test/PARTS..., e.g. ('basic', 'server.py')."""
    return os.path.join(TEST, *parts)


def toy(name: str, server: str, *args: str, **extra: object) -> dict:
    """A servers() entry NAME running `python SERVER --name NAME ARGS...`;
    EXTRA adds further keys."""
    cmd = [sys.executable, server, '--name', name, *args]
    return {'name': name, 'cmd': cmd, **extra}
