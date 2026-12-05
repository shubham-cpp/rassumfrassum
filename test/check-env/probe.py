"""Preset for check-env: fails to import unless the env is systemd's."""

import os

assert 'CHECK_ENV_LEAK' not in os.environ, 'inherited env leaked'
note = os.environ.get('CHECK_ENV_NOTE')
assert note == 'two\nlines', f'CHECK_ENV_NOTE={note!r}'


def servers():
    return []
