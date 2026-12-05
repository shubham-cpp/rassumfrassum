#!/usr/bin/env python
"""Server for logic-class-equals-flag: answers hover with 'from-server'."""

from rassumfrassum.test2 import run_toy_server

run_toy_server(
    name='toy',
    capabilities={'hoverProvider': True},
    request_handlers={
        'textDocument/hover': lambda msg_id, params: {'contents': 'from-server'}
    },
)
