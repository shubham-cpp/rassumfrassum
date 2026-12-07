#!/usr/bin/env python
"""Toy server for check-ok: --name sets serverInfo.name;
--no-server-info leaves it out."""

from test2 import run_toy_server, toy_args

opts = toy_args('toy', no_server_info=True)
handlers = {}
if opts.no_server_info:
    handlers['initialize'] = lambda msg_id, params: {
        'capabilities': {'hoverProvider': True}
    }
run_toy_server(
    name=opts.name,
    capabilities={'hoverProvider': True},
    request_handlers=handlers,
    opts=opts,
)
