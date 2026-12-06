"""s1 and s2 (python) each publish a real and a noise diagnostic; the
logic class's hook drops "noise", or raises with HOOK=raise."""

import json
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy

DIAGS = [
    {'code': 'X', 'message': 'real'},
    {'code': 'Y', 'message': 'some noise'},
]


def servers():
    return [
        toy(s, {'languages': ['python']}, '--publish-diags', json.dumps(DIAGS))
        for s in ('s1', 's2')
    ]


def logic_class():
    from dflogic import StatsLogic

    class Hook(StatsLogic):
        def diagnostic_filter(self, server, uri, diags):
            if os.environ['HOOK'] == 'raise':
                raise RuntimeError('hook bug')
            return [d for d in diags if 'noise' not in d['message']]

    return Hook
