"""Primary s1 handles only python, s2 typescript."""

from dfkit import toy

CAPS = {'callHierarchyProvider': True}


def servers():
    return [
        toy('s1', {'languages': ['python']}, caps=CAPS),
        toy('s2', {'languages': ['typescript']}, caps=CAPS),
    ]
