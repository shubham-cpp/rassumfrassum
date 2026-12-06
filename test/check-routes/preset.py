"""check-routes: s1 (hover) and s2 (hover, codeAction).  Routes
hover: all, unless $CHECK_ROUTES_NONE is set."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import toy


def servers():
    return [toy('s1'), toy('s2', {'codeActionProvider': True})]


if not os.environ.get('CHECK_ROUTES_NONE'):
    routes = {'hover': 'all'}
