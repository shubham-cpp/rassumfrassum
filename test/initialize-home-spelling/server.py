#!/usr/bin/env python
"""Server for initialize-home-spelling: echo the root it was given in
its capabilities."""

from test2 import run_toy_server, toy_args

args = toy_args('s1')


def initialize(_msg_id, params):
    params = params or {}
    got = {
        'rootUri': params.get('rootUri'),
        'rootPath': params.get('rootPath'),
        'folders': [f['uri'] for f in params.get('workspaceFolders') or []],
    }
    return {
        'capabilities': {'hoverProvider': True, 'experimental': {'got': got}},
        'serverInfo': {'name': args.name, 'version': '1.0.0'},
    }


run_toy_server(
    name=args.name, opts=args, request_handlers={'initialize': initialize}
)
