#!/usr/bin/env python
"""Toy server for check-hover-sample.  --caps JSON replaces the
capabilities (the toys advertise hover by default); --hover-error
answers hover with an error, --hover-null with null."""

import json

from test2 import run_toy_server, toy_args

opts = toy_args(
    'toy',
    caps={'type': json.loads, 'default': None},
    hover_error=True,
    hover_null=True,
)
handlers = {}
if opts.hover_null:
    handlers['textDocument/hover'] = lambda msg_id, params: None
if opts.caps is not None:
    handlers['initialize'] = lambda msg_id, params: {
        'capabilities': opts.caps,
        'serverInfo': {'name': opts.name, 'version': '1.0.0'},
    }
raw = {}
if opts.hover_error:
    raw['textDocument/hover'] = lambda msg_id, params, send: send(
        {
            'jsonrpc': '2.0',
            'id': msg_id,
            'error': {'code': -32603, 'message': 'CHECK-HS-HOVER-BOOM'},
        }
    )
run_toy_server(
    name=opts.name,
    request_handlers=handlers,
    raw_request_handlers=raw,
    opts=opts,
)
