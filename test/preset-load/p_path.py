import os

path_prepend = ['~/b', '/a']


def servers():
    # servers() must see the prepended PATH
    return [['echo', os.environ['PATH']]]
