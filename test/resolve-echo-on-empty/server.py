#!/usr/bin/env python
"""Server for resolve-echo-on-empty: advertises codeLens and
documentLink resolve.  Run with --silent, it answers only initialize
and shutdown."""

import argparse

from test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name='s1',
    opts=args,
    capabilities={
        'codeLensProvider': {'resolveProvider': True},
        'documentLinkProvider': {'resolveProvider': True},
    },
)
