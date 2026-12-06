"""Code-action kinds (SC 6).  Mode `full` (default): s1 and s2 both
offer source.fixAll and source.organizeImports, `kinds` sends source.*
to s2 and s3; s3 advertises only quickfix, so the overlap filter has
something to drop; s4 advertises refactor.extract; s1 alone offers
source.s1only, so advertisement filtering shows.  Mode `single`: only
s1 offers code actions (s2 has none), so s1 is the single responder."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import toy

KINDS = ['source.fixAll', 'source.organizeImports', 'quickfix']
MODE = os.environ.get('ROUTE_MODE', 'full')


def provider(kinds):
    return {
        'codeActionProvider': {
            'codeActionKinds': kinds,
            'resolveProvider': True,
        }
    }


def servers():
    if MODE == 'single':
        k1 = ['source.fixAll', 'quickfix']
        return [toy('s1', provider(k1), kinds=k1), toy('s2', {})]
    k1 = [*KINDS, 'source.s1only']
    return [
        toy('s1', provider(k1), kinds=k1),
        toy('s2', provider(KINDS), kinds=KINDS),
        toy('s3', provider(['quickfix']), kinds=['quickfix']),
        toy('s4', provider(['refactor.extract']), kinds=['refactor.extract']),
    ]


routes = {'code-action': {'kinds': {'source': ['s2', 's3']}}}
