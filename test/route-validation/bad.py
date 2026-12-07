"""One toy server; routes from cases.py by $ROUTE_CASE.  The
`intercepted` case uses a logic class that intercepts hover."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cases import CASES, WARNINGS
from presetkit import scenario_file, toy

from rassumfrassum.frassum import LspLogic

CASE = os.environ['ROUTE_CASE']


class HoverLogic(LspLogic):
    intercepts = frozenset({'hover'})


def servers():
    pid = os.path.join(os.environ['ROUTE_DIR'], f'{CASE}.pid')
    server = scenario_file('route-named-format', 'server.py')
    return [toy('s1', server, '--pid-file', pid)]


def logic_class():
    return HoverLogic if CASE == 'intercepted' else LspLogic


ROUTES = {**CASES, **WARNINGS}[CASE][0]
if CASE == 'fn-list':

    def routes():
        return ROUTES
else:
    routes = ROUTES
