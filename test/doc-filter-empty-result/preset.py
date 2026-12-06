"""s1 python, s2 typescript; nobody handles css."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy

CAPS = {
    'codeActionProvider': True,
    'diagnosticProvider': {
        'interFileDependencies': False,
        'workspaceDiagnostics': False,
    },
}


def servers():
    return [
        toy(
            's1',
            {'languages': ['python']},
            '--kinds',
            '["quickfix"]',
            caps=CAPS,
        ),
        toy(
            's2',
            {'languages': ['typescript']},
            '--kinds',
            '["quickfix"]',
            caps=CAPS,
        ),
    ]


def logic_class():
    from dflogic import StatsLogic

    return StatsLogic
