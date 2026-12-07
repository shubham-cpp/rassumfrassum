#!/usr/bin/env python
"""Toy server for check-init-timeout: --init-error answers initialize
with a JSON-RPC error."""

from test2 import run_toy_server, toy_args

opts = toy_args('toy', init_error=True)
raw = {}
if opts.init_error:
    raw['initialize'] = lambda msg_id, params, send: send(
        {
            'jsonrpc': '2.0',
            'id': msg_id,
            'error': {'code': -32603, 'message': 'CHECK-IT-INIT-BOOM'},
        }
    )
run_toy_server(
    name=opts.name,
    capabilities={'hoverProvider': True},
    raw_request_handlers=raw,
    opts=opts,
)
