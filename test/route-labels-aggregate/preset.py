"""hover: [s2, s1]."""

import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "route-named-format")
)
from routekit import toy


def servers():
    return [toy('s1'), toy('s2'), toy('s3')]  # s3 is not routed


routes = {'hover': ['s2', 's1']}
