#!/usr/bin/env python
"""Server for pull-diagnostics-result-ids: each pull says which
previousResultId it got.  --flaky: the first pull errors and the
third says 'unchanged' whatever it was sent."""

import argparse

from rassumfrassum.test2 import make_diagnostic, run_toy_server

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--flaky', action='store_true')
args = parser.parse_args()
pulls = 0


def pull(msg_id, params, send):
    global pulls
    pulls += 1
    reply: dict = {'jsonrpc': '2.0', 'id': msg_id}
    prev = params.get('previousResultId')
    rid = f'{args.name}-{pulls}'
    if args.flaky and pulls == 1:
        reply['error'] = {'code': -32603, 'message': 'not yet'}
    elif args.flaky and pulls == 3:
        reply['result'] = {'kind': 'unchanged', 'resultId': rid}
    else:
        msg = f'{args.name} pull {pulls} prev={prev}'
        diag = make_diagnostic(0, 0, 1, 1, msg, args.name)
        reply['result'] = {'kind': 'full', 'resultId': rid, 'items': [diag]}
    send(reply)


run_toy_server(
    name=args.name,
    capabilities={'diagnosticProvider': {'interFileDependencies': False}},
    raw_request_handlers={'textDocument/diagnostic': pull},
)
