#!/usr/bin/env python
"""Server for streaming-pull-retrigger-bounded: every pull fails, as
--mode says:

  nodata    -32802, no data
  null      -32802, data: null
  false     -32802, data: {retriggerRequest: false}
  rf-true   -32803, data: {retriggerRequest: true}
  sentinel  succeed; a client's pull (int id) is answered 500 ms late"""

import argparse
import asyncio

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument('--mode', required=True)
toy_options(parser)
args = parser.parse_args()

ERRORS = {
    'nodata': {'code': -32802, 'message': 'cancelled'},
    'null': {'code': -32802, 'message': 'cancelled', 'data': None},
    'false': {
        'code': -32802,
        'message': 'cancelled',
        'data': {'retriggerRequest': False},
    },
    'rf-true': {
        'code': -32803,
        'message': 'failed',
        'data': {'retriggerRequest': True},
    },
}


def diagnostic(msg_id, _params, send):
    if args.mode != 'sentinel':
        send({'jsonrpc': '2.0', 'id': msg_id, 'error': ERRORS[args.mode]})
        return
    reply = {
        'jsonrpc': '2.0',
        'id': msg_id,
        'result': {'kind': 'full', 'resultId': 'r1', 'items': []},
    }
    late = 0.5 if isinstance(msg_id, int) else 0
    asyncio.get_running_loop().call_later(late, send, reply)


run_toy_server(
    name=args.name,
    opts=args,
    capabilities={
        'textDocumentSync': 1,
        'diagnosticProvider': {
            'interFileDependencies': False,
            'workspaceDiagnostics': False,
        },
    },
    raw_request_handlers={'textDocument/diagnostic': diagnostic},
)
