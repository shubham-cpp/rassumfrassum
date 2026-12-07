#!/usr/bin/env python
"""
Server that provides renameProvider capability.
"""

from test2 import run_toy_server, toy_args

args = toy_args(
    has_rename={
        'action': 'store_true',
        'help': 'Whether this server provides rename',
    }
)

# Build capabilities based on args
capabilities = {'hoverProvider': True}
if args.has_rename:
    capabilities['renameProvider'] = True


def handle_rename(msg_id, params):
    """Return a workspace edit from this server."""
    return {
        'changes': {
            'file:///test.py': [
                {
                    'range': {
                        'start': {'line': 0, 'character': 0},
                        'end': {'line': 0, 'character': 10},
                    },
                    'newText': f'renamed_by_{args.name}',
                }
            ]
        }
    }


run_toy_server(
    name=args.name,
    capabilities=capabilities,
    request_handlers={'textDocument/rename': handle_rename},
)
