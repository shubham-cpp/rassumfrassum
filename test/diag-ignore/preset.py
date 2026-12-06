"""s1 publishes codes A and B for each document it is given, and for
the untracked u.py; it ignores code A, and C by its effective source."""

import json
import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy, uri

DIAGS = [
    {'code': 'A', 'data': {'k': 'a'}},
    {'code': 'B', 'data': {'k': 'b'}},
    {'code': 'C'},
]
# C has no source: the rule sees the effective one, the label
PULL = os.environ.get('DIAG_MODE') in ('pull', 'spull')
RULES = [{'code': 'A'}, {'code': 'C', 'source': '^s1$'}]


def servers():
    extra = [
        '--publish-diags',
        json.dumps(DIAGS),
        '--publish-diags-also',
        uri('u.py'),
    ]
    if PULL:
        extra.append('--pull-diags')
    return [
        toy(
            's1',
            {
                'languages': ['python'],
                'diagnostics': {'ignore': RULES},
            },
            *extra,
        )
    ]


def logic_class():
    from dflogic import StatsLogic

    return StatsLogic
