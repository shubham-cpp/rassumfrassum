#!/usr/bin/env python
"""Server for client-string-id-rass0: run_toy_server with a pull
diagnostic provider that never answers, so rass's pulls stay in
flight."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
toy_options(parser)
args = parser.parse_args()

run_toy_server(
    name='s1',
    opts=args,
    capabilities={
        'diagnosticProvider': {
            'interFileDependencies': False,
            'workspaceDiagnostics': False,
        }
    },
    raw_request_handlers={'textDocument/diagnostic': lambda *_: None},
)
