#!/usr/bin/env python
"""Server for empty-list-replies: --colors advertises colorProvider
and answers with nothing."""

from test2 import run_toy_server, toy_args

args = toy_args(colors=True)

run_toy_server(
    name=args.name,
    capabilities={'colorProvider': True} if args.colors else {},
    request_handlers={
        'textDocument/documentColor': lambda i, p: None,
        'textDocument/colorPresentation': lambda i, p: None,
    },
)
