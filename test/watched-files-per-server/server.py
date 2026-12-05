#!/usr/bin/env python
"""Server for watched-files-per-server: run_toy_server, plus

test/register    ->  client/registerCapability with --regs, a JSON list
                     of {"id", "watchers"}
test/unregister  ->  client/unregisterCapability for the ids in --unreg"""

import argparse
import json

from rassumfrassum.json import write_message_sync
from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument('--regs', default='[]')
parser.add_argument('--unreg', default='[]')
toy_options(parser)
args = parser.parse_args()


def send_request(method, params):
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'id': f'{args.name}-{method}',
            'method': method,
            'params': params,
        }
    )


def register(_params):
    regs = [
        {
            'id': r['id'],
            'method': 'workspace/didChangeWatchedFiles',
            'registerOptions': {'watchers': r['watchers']},
        }
        for r in json.loads(args.regs)
    ]
    send_request('client/registerCapability', {'registrations': regs})


def unregister(_params):
    ids = json.loads(args.unreg)
    # The LSP spells it 'unregisterations'
    send_request(
        'client/unregisterCapability',
        {
            'unregisterations': [
                {'id': i, 'method': 'workspace/didChangeWatchedFiles'}
                for i in ids
            ]
        },
    )


run_toy_server(
    name=args.name,
    opts=args,
    notification_handlers={
        'test/register': register,
        'test/unregister': unregister,
    },
)
