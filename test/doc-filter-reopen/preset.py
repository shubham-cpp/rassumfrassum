"""s1 handles python, s2 typescript."""

from dfkit import toy


def servers():
    return [
        toy('s1', {'languages': ['python']}),
        toy('s2', {'languages': ['typescript']}),
    ]
