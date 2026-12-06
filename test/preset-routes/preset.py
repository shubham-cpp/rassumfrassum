"""routes() returning a dict; run.sh adds --route rename=s1."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import toy

CAPS = {
    'documentFormattingProvider': True,
    'renameProvider': True,
    'hoverProvider': True,
    'inlayHintProvider': True,
}


def servers():
    return [toy('s1', CAPS), toy('s2', CAPS)]


def routes():
    return {'format': 's2', 'rename': 's2', 'hover': 's2'}
