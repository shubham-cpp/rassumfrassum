"""format: s2, and s2 has no static documentFormattingProvider."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import toy


def servers():
    return [toy('s1', {'documentFormattingProvider': True}), toy('s2')]


routes = {'format': 's2'}
