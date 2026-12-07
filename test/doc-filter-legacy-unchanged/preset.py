"""argv entries, no selectors: every server gets every document."""

from dfkit import toy


def servers():
    return [toy(s)['cmd'] for s in ('s1', 's2', 's3')]
