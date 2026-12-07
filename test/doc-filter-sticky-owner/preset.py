"""s1 python, s2 typescript, both with semantic tokens; s1 owns them."""

from dfkit import toy

CAPS = {
    'semanticTokensProvider': {
        'legend': {'tokenTypes': ['x'], 'tokenModifiers': []},
        'full': True,
    }
}


def servers():
    return [
        toy('s1', {'languages': ['python']}, caps=CAPS),
        toy('s2', {'languages': ['typescript']}, caps=CAPS),
    ]
