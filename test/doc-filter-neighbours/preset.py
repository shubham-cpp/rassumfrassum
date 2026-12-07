"""s1 python, s2 typescript, both inter-file pull servers."""

from dfkit import toy

PULL = {'diagnosticProvider': {'interFileDependencies': True}}


def servers():
    return [
        toy('s1', {'languages': ['python']}, caps=PULL),
        toy('s2', {'languages': ['typescript']}, caps=PULL),
    ]
