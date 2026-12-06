"""s1 handles python, s2 typescript (SPEC-doc-filters §3)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfkit import toy


def servers():
    return [
        toy('s1', {'languages': ['python']}),
        toy('s2', {'languages': ['typescript']}),
    ]
