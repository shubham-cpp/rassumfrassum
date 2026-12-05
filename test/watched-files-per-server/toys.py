"""Preset for watched-files-per-server: s1, s2 and s3, each recording
into $REC_DIR."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# s1: one registration, Create only; unregistered in round 2
# s2: two registrations for TOML files; one unregistered in round 2
# s3: a RelativePattern, Change|Delete, with s1's registration id
SERVERS = {
    's1': (
        [{'id': 'r1', 'watchers': [{'globPattern': 'src/**/*.py', 'kind': 1}]}],
        ['r1'],
    ),
    's2': (
        [
            {'id': 'r2a', 'watchers': [{'globPattern': '**/*.toml'}]},
            {'id': 'r2b', 'watchers': [{'globPattern': '*.{toml,ini}'}]},
        ],
        ['r2a'],
    ),
    's3': (
        [
            {
                'id': 'r1',  # the same id as s1's: ids are per server
                'watchers': [
                    {
                        'globPattern': {
                            'baseUri': 'file:///w/src',
                            'pattern': '**/*.py',
                        },
                        'kind': 6,
                    }
                ],
            }
        ],
        [],
    ),
}


def servers():
    rec = os.environ['REC_DIR']
    return [
        {
            'name': name,
            'cmd': [
                sys.executable,
                os.path.join(HERE, 'server.py'),
                '--name',
                name,
                '--regs',
                json.dumps(regs),
                '--unreg',
                json.dumps(unreg),
                '--record',
                os.path.join(rec, f'{name}.rec'),
            ],
        }
        for name, (regs, unreg) in SERVERS.items()
    ]
