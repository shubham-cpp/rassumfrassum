#!/usr/bin/env python
"""
Server that provides codeActionProvider capability.
"""

from test2 import run_toy_server, toy_args

args = toy_args(
    has_code_actions={
        'action': 'store_true',
        'help': 'Whether this server provides code actions',
    }
)

# Build capabilities based on args
capabilities = {'hoverProvider': True}
if args.has_code_actions:
    capabilities['codeActionProvider'] = True


def handle_code_action(msg_id, params):
    """Return a code action specific to this server."""
    return [{'title': f'Fix from {args.name}', 'kind': 'quickfix'}]


run_toy_server(
    name=args.name,
    capabilities=capabilities,
    request_handlers={'textDocument/codeAction': handle_code_action},
)
