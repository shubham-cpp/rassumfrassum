"""inlay-hints: none."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import toy


def servers():
    return [
        toy('s1', {'inlayHintProvider': True}),
        toy('s2', {'inlayHintProvider': True}),
    ]


routes = {'inlay-hints': 'none'}
