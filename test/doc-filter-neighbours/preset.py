"""s1 python, s2 typescript, both inter-file pull servers."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy

PULL = {'diagnosticProvider': {'interFileDependencies': True}}


def servers():
    return [
        toy('s1', {'languages': ['python']}, caps=PULL),
        toy('s2', {'languages': ['typescript']}, caps=PULL),
    ]
