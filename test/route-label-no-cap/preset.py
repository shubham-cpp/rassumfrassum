"""format: s2, and s2 has no static documentFormattingProvider."""

from routekit import toy


def servers():
    return [toy('s1', {'documentFormattingProvider': True}), toy('s2')]


routes = {'format': 's2'}
