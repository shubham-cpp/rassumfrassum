"""s1 lacks codeLensProvider.  ROUTE_MODE=primary adds routes."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import toy

HL = {'documentHighlightProvider': True}


def servers():
    return [
        toy('s1', HL),
        toy('s2', {**HL, 'codeLensProvider': {'x-owner': 's2'}}),
    ]


if os.environ.get('ROUTE_MODE') == 'primary':
    routes = {'code-lens': 'primary', 'document-highlight': 'first'}
