"""s1 python, s2 typescript; both publish on didOpen/didChange."""

from dfkit import toy


def logic_class():
    from dflogic import LongAggLogic

    return LongAggLogic


def servers():
    return [
        toy('s1', {'languages': ['python']}, '--publish-did'),
        toy('s2', {'languages': ['typescript']}, '--publish-did'),
    ]
