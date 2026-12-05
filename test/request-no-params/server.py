#!/usr/bin/env python
"""Server for request-no-params: reports whether 'params' came at all."""

from rassumfrassum.test2 import run_toy_server

run_toy_server(
    name='toy',
    request_handlers={
        'custom/echo': lambda msg_id, params: {
            'absent': params is None,
            'params': params,
        }
    },
)
