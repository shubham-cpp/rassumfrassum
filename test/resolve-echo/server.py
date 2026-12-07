#!/usr/bin/env python
"""Server for resolve-echo.  s1: codeLens without resolve, documentLink
with it (a link with data "nowhere" resolves to null); s2: codeLens
with resolve.  A resolve a server cannot do is an error."""

from test2 import run_toy_server, toy_args

args = toy_args()
NAME = args.name


def refuse(msg_id, params, send):
    error = {'code': -32601, 'message': f'{NAME} cannot resolve'}
    send({'jsonrpc': '2.0', 'id': msg_id, 'error': error})


def resolve(i, p):
    return None if p.get('data') == 'nowhere' else {**p, 'by': NAME}


s1 = NAME == 's1'
run_toy_server(
    name=NAME,
    capabilities={
        'codeLensProvider': {'resolveProvider': not s1},
        'documentLinkProvider': {'resolveProvider': s1},
    },
    request_handlers={'documentLink/resolve': resolve} if s1 else {},
    raw_request_handlers={'codeLens/resolve': refuse} if s1 else {},
)
