"""s1 handles languageId a, s2 b; both prepare renames."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "doc-filter-routing"
    ),
)
from dfkit import toy

CAPS = {'renameProvider': {'prepareProvider': True}}


def servers():
    return [
        toy('s1', {'languages': ['a']}, caps=CAPS),
        toy('s2', {'languages': ['b']}, caps=CAPS),
    ]
