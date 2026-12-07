"""s1 handles languageId a, s2 b; both prepare renames."""

from dfkit import toy

CAPS = {'renameProvider': {'prepareProvider': True}}


def servers():
    return [
        toy('s1', {'languages': ['a']}, caps=CAPS),
        toy('s2', {'languages': ['b']}, caps=CAPS),
    ]
