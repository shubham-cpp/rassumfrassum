from rassumfrassum.frassum import LspLogic


class Logic(LspLogic):
    marker = 'p1'


def servers():
    return [['p1-server']]


def logic_class():
    return Logic
