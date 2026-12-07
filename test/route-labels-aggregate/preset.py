"""hover: [s2, s1]."""

from routekit import toy


def servers():
    return [toy('s1'), toy('s2'), toy('s3')]  # s3 is not routed


routes = {'hover': ['s2', 's1']}
