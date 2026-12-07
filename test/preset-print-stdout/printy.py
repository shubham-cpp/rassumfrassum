"""Preset for preset-print-stdout: prints to stdout at import, in
servers(), and from a subprocess.  None of it may reach the client."""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

print('PRESET-IMPORT')


def servers():
    print('PRESET-SERVERS')
    subprocess.run([sys.executable, '-c', "print('PRESET-CHILD')"], check=True)
    return [
        {
            'name': 's1',
            'cmd': [sys.executable, os.path.join(HERE, '..', 'toy.py')],
        }
    ]
