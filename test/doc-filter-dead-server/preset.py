"""s1, s2 python, s3 typescript; s2 dies on didSave."""

from dfkit import toy


def logic_class():
    from dflogic import LongAggLogic

    return LongAggLogic


def servers():
    return [
        toy('s1', {'languages': ['python']}, '--publish-did'),
        toy(
            's2',
            {'languages': ['python']},
            '--publish-did',
            '--crash-on',
            'textDocument/didSave',
        ),
        toy('s3', {'languages': ['typescript']}, '--publish-did'),
    ]
