#!/usr/bin/env python
"""Server for error-precedence: it answers 'textDocument/definition'
at line N with the error code CODES[N] (-32802 carries data), and the
message '<name> failed'."""

from test2 import run_toy_server, toy_args

args = toy_args('s1', codes={'required': True, 'help': 'comma-separated codes'})
CODES = [int(c) for c in args.codes.split(',')]


def definition(msg_id, params, send):
    code = CODES[params['position']['line']]
    error = {'code': code, 'message': f'{args.name} failed'}
    if code == -32802:
        error['data'] = {'retriggerRequest': False, 'from': args.name}
    send({'jsonrpc': '2.0', 'id': msg_id, 'error': error})


run_toy_server(
    name=args.name,
    opts=args,
    capabilities={'definitionProvider': True},
    raw_request_handlers={'textDocument/definition': definition},
)
