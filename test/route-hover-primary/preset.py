"""hover: primary under a logic class with merge_hover = True."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import toy

from rassumfrassum.frassum import LspLogic


class MergingLogic(LspLogic):
    merge_hover = True


def servers():
    return [toy('s1'), toy('s2')]


def logic_class():
    return MergingLogic


routes = {'hover': 'primary'}
