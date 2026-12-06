"""One toy server; routes from cases.py by $ROUTE_CASE.  The
`intercepted` case uses a logic class that intercepts hover."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cases import CASES, WARNINGS

from rassumfrassum.frassum import LspLogic

CASE = os.environ['ROUTE_CASE']


class HoverLogic(LspLogic):
    intercepts = frozenset({'hover'})


def servers():
    pid = os.path.join(os.environ['ROUTE_DIR'], f'{CASE}.pid')
    server = os.path.join(HERE, '..', 'route-named-format', 'server.py')
    return [
        {
            'name': 's1',
            'cmd': [sys.executable, server, '--name', 's1', '--pid-file', pid],
        }
    ]


def logic_class():
    return HoverLogic if CASE == 'intercepted' else LspLogic


ROUTES = {**CASES, **WARNINGS}[CASE][0]
if CASE == 'fn-list':

    def routes():
        return ROUTES
else:
    routes = ROUTES
