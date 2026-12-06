"""s1 and s3 handle python, s2 typescript (SPEC-doc-filters §3).  s1
poses as Ruby LSP, which gets a range-less didChange as a reopen."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dfkit import toy


def servers():
    return [
        toy('s1', {'languages': ['python']}, sname='Ruby LSP'),
        toy('s2', {'languages': ['typescript']}),
        toy('s3', {'languages': ['python']}),
    ]
