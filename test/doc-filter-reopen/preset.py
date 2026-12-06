"""s1 handles python, s2 typescript."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy


def servers():
    return [
        toy('s1', {'languages': ['python']}),
        toy('s2', {'languages': ['typescript']}),
    ]
