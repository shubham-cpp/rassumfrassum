"""s1 and s2 (both hover).  $ROUTE_MODE: `route` (InterceptLogic plus
hover: s2), `plain` (InterceptLogic, no route), `lspl` (LspLogic plus
hover: s2, for --logic-class overrides)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'route-named-format'))
from intercept_logic import InterceptLogic
from routekit import toy

from rassumfrassum.frassum import LspLogic

MODE = os.environ['ROUTE_MODE']


def servers():
    pid = os.path.join(os.environ['ROUTE_REC'], 'launched')
    return [toy('s1', None, '--pid-file', pid), toy('s2')]


def logic_class():
    return LspLogic if MODE == 'lspl' else InterceptLogic


if MODE != 'plain':
    routes = {'hover': 's2'}
