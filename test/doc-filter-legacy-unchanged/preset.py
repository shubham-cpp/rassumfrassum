"""argv entries, no selectors: every server gets every document."""

import os
import sys

sys.path.insert(
    0,
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), '..', 'doc-filter-routing'
    ),
)
from dfkit import toy


def servers():
    return [toy(s)['cmd'] for s in ('s1', 's2', 's3')]
