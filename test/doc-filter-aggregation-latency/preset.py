"""s1 python, s2 typescript; both publish on didOpen/didChange."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "doc-filter-routing"
    ),
)
from dfkit import toy


def logic_class():
    from dflogic import LongAggLogic

    return LongAggLogic


def servers():
    return [
        toy('s1', {'languages': ['python']}, '--publish-did'),
        toy('s2', {'languages': ['typescript']}, '--publish-did'),
    ]
