"""Primary s1 handles only python, s2 typescript."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy

CAPS = {'callHierarchyProvider': True}


def servers():
    return [
        toy('s1', {'languages': ['python']}, caps=CAPS),
        toy('s2', {'languages': ['typescript']}, caps=CAPS),
    ]
