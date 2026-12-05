#!/usr/bin/env python
"""Server for executecommand-seeding: both list shared.cmd; s2 also
offers a completion item whose resolve carries a command."""

import argparse

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
toy_options(parser)
args = parser.parse_args()
NAME = args.name

caps: dict = {
    'textDocumentSync': {'openClose': True, 'change': 1},
    'executeCommandProvider': {'commands': ['shared.cmd', f'{NAME}.only']},
}
handlers = {
    'workspace/executeCommand': lambda i, p: f'{NAME} ran {p["command"]}',
}
if NAME == 's2':
    caps['completionProvider'] = {'resolveProvider': True}
    handlers['textDocument/completion'] = lambda i, p: [
        {'label': 'go', 'data': 1}
    ]
    handlers['completionItem/resolve'] = lambda i, p: {
        **p,
        'command': {'title': 'Go', 'command': 'shared.cmd'},
    }
run_toy_server(
    name=NAME, capabilities=caps, request_handlers=handlers, opts=args
)
