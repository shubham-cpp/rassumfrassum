#!/usr/bin/env python
"""Server for registration-id-namespacing: run_toy_server, plus

test/register    {NAME: [{"id", "watchers"}]}  ->  client/registerCapability
test/unregister  {NAME: [id, ...]}             ->  client/unregisterCapability

Each acts only on the entry for this server's --name, if any."""

import itertools

from test2 import run_toy_server, toy_args

from rassumfrassum.json import write_message_sync

args = toy_args('s1')
ids = itertools.count()

WATCH = 'workspace/didChangeWatchedFiles'


def send_request(method, params):
    write_message_sync(
        {
            'jsonrpc': '2.0',
            'id': f'{args.name}-{next(ids)}',
            'method': method,
            'params': params,
        }
    )


def register(params):
    if regs := params.get(args.name):
        send_request(
            'client/registerCapability',
            {
                'registrations': [
                    {
                        'id': r['id'],
                        'method': WATCH,
                        'registerOptions': {'watchers': r['watchers']},
                    }
                    for r in regs
                ]
            },
        )


def unregister(params):
    if unregs := params.get(args.name):
        send_request(
            'client/unregisterCapability',
            {'unregisterations': [{'id': i, 'method': WATCH} for i in unregs]},
        )


run_toy_server(
    name=args.name,
    opts=args,
    notification_handlers={
        'test/register': register,
        'test/unregister': unregister,
    },
)
