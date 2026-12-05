from rassumfrassum.frassum import LspLogic


class Logic(LspLogic):
    marker = 'p2'


def servers():
    return [['p2-server']]


def logic_class():
    return Logic
