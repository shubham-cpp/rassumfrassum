"""hover: primary under a logic class with merge_hover = True."""

from routekit import toy

from rassumfrassum.frassum import LspLogic


class MergingLogic(LspLogic):
    merge_hover = True


def servers():
    return [toy('s1'), toy('s2')]


def logic_class():
    return MergingLogic


routes = {'hover': 'primary'}
