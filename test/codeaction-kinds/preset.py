"""s1 and s2 both offer source.fixAll and source.organizeImports;
`kinds` sends source.* to s2.  s3 advertises only quickfix, and is
in source's targets so the overlap filter has something to drop.
s4 advertises no kinds, so the filter always keeps it."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import toy

KINDS = ['source.fixAll', 'source.organizeImports', 'quickfix']


def servers():
    both = {'codeActionProvider': {'codeActionKinds': KINDS}}
    s3 = {'codeActionProvider': {'codeActionKinds': ['quickfix']}}
    return [
        toy('s1', both, kinds=KINDS),
        toy('s2', both, kinds=KINDS),
        toy('s3', s3, kinds=['quickfix']),
        toy('s4', {'codeActionProvider': True}, kinds=['refactor.extract']),
    ]


routes = {'code-action': {'kinds': {'source': ['s2', 's3']}}}
