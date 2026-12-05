#!/usr/bin/env python
"""Toy for crash-diagnostics-cleared.  For an opened document, and for
each URI in the notification 'test/publishRaw {uris}', it publishes
one diagnostic "<name> says" if the URI's basename was given with
--diag, else [] (always [] with "clear": true; only the server
named "only", if given).  --quiet-on BASENAME: publish nothing for it.
Harness flags from toy_options."""

import argparse
import os

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import make_diagnostic, run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--diag', action='append', default=[])
parser.add_argument('--quiet-on', action='append', default=[])
toy_options(parser)
args = parser.parse_args()


def publish(uri, clear=False):
    if os.path.basename(uri) in args.quiet_on:
        return
    diags = (
        [make_diagnostic(0, 0, 1, 1, f'{args.name} says', args.name)]
        if os.path.basename(uri) in args.diag and not clear
        else []
    )
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'method': 'textDocument/publishDiagnostics',
            'params': {'uri': uri, 'diagnostics': diags},
        }
    )


run_toy_server(
    name=args.name,
    capabilities={
        'textDocumentSync': {'openClose': True, 'change': 1, 'save': True}
    },
    notification_handlers={
        'textDocument/didOpen': lambda p: publish(p['textDocument']['uri']),
        'test/publishRaw': lambda p: [
            publish(u, p.get('clear', False))
            for u in p['uris']
            if p.get('only', args.name) == args.name
        ],
    },
    opts=args,
)
