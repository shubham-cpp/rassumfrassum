"""inlay-hints: none."""

from routekit import toy


def servers():
    return [
        toy('s1', {'inlayHintProvider': True}),
        toy('s2', {'inlayHintProvider': True}),
    ]


routes = {'inlay-hints': 'none'}
