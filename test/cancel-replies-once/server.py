#!/usr/bin/env python
"""
Server for cancel-replies-once: answers definition after --delay MS.
With --command NAME, it provides command NAME, which finishes only
after the server receives a $/cancelRequest, or, if NAME ends in
'.never', only after 5 s, cancel or not.
"""

import argparse
import asyncio

from rassumfrassum.test2 import log, run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', default='s1')
parser.add_argument(
    '--delay',
    metavar='MS',
    type=int,
    default=0,
    help='answer textDocument/definition after MS ms',
)
parser.add_argument(
    '--command', metavar='NAME', help='provide workspace/executeCommand NAME'
)
toy_options(parser)
args = parser.parse_args()


async def handle_definition(msg_id, params):
    await asyncio.sleep(args.delay / 1000)
    log(args.name, f'answering definition {msg_id}')
    return [
        {
            'uri': f'file:///{args.name}.py',
            'range': {
                'start': {'line': 0, 'character': 0},
                'end': {'line': 0, 'character': 1},
            },
        }
    ]


cancels: dict[object, asyncio.Event] = {}


def cancel_event(req_id) -> asyncio.Event:
    return cancels.setdefault(req_id, asyncio.Event())


def handle_cancel(params):
    log(args.name, f'got $/cancelRequest for {params}')
    cancel_event(params['id']).set()


async def handle_execute_command(msg_id, params):
    if params['command'].endswith('.never'):
        # Too late: rass has given up on it and replied -32800
        await asyncio.sleep(5)
        return {'done': args.name, 'late': True}
    # Like a server that finishes its edit even though it was cancelled
    await asyncio.wait_for(cancel_event(msg_id).wait(), 10)
    log(args.name, f'command {msg_id} done after the cancel')
    return {'done': args.name}


caps = {'definitionProvider': True}
if args.command:
    caps['executeCommandProvider'] = {'commands': [args.command]}

run_toy_server(
    name=args.name,
    capabilities=caps,
    request_handlers={
        'textDocument/definition': handle_definition,
        'workspace/executeCommand': handle_execute_command,
    },
    notification_handlers={'$/cancelRequest': handle_cancel},
    opts=args,
)
