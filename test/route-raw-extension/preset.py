"""s1 and s2 both answer tsserver/request and textDocument/fooBar;
RAW_ROUTES=1 adds a route for the unknown standard-namespace key."""

import os

from routekit import toy


def servers():
    return [toy('s1'), toy('s2')]


if os.environ.get('RAW_ROUTES'):
    routes = {'textDocument/fooBar': 's2'}
