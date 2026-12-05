#!/usr/bin/env python
"""Toy server for crash-* scenarios: hover (toy default), a code
action naming the server (after --action-delay MS), and with
--definition a definition.  --die-in-action MS: codeAction exits 5
after MS instead of answering.  --exit-at-start: exit 4 at once.
--hold-stdout: start a sleeper that keeps our stdout open.
--command NAME: own executeCommand NAME (answered with our name).
--ask-then-die: on hover, send workspace/configuration and exit 6
without answering either.  --hover-name: hover answers our name.
Harness flags from toy_options."""

import argparse
import asyncio
import os
import subprocess
import sys

from rassumfrassum.test2 import run_toy_server, toy_options

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
parser.add_argument('--action-delay', metavar='MS', type=int, default=0)
parser.add_argument('--definition', action='store_true')
parser.add_argument('--die-in-action', metavar='MS', type=int)
parser.add_argument('--exit-at-start', action='store_true')
parser.add_argument('--hold-stdout', action='store_true')
parser.add_argument('--ask-then-die', action='store_true')
parser.add_argument('--command', metavar='NAME')
parser.add_argument('--hover-name', action='store_true')
toy_options(parser)
args = parser.parse_args()
if args.exit_at_start:
    sys.exit(4)
if args.hold_stdout:
    # In our process group, so the reaper ends it
    subprocess.Popen(
        [sys.executable, '-c', 'import time; time.sleep(600)'],
        stdin=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


async def code_action(_id, _params):
    await asyncio.sleep(args.action_delay / 1000)
    if args.die_in_action is not None:
        await asyncio.sleep(args.die_in_action / 1000)
        os._exit(5)
    return [{'title': f'{args.name} fix'}]


capabilities = {
    'textDocumentSync': {'openClose': True, 'change': 1, 'save': True},
    'codeActionProvider': True,
}
handlers = {'textDocument/codeAction': code_action}
if args.definition:
    capabilities['definitionProvider'] = True
    handlers['textDocument/definition'] = lambda i, p: [
        {
            'uri': p['textDocument']['uri'],
            'range': {
                'start': {'line': 0, 'character': 0},
                'end': {'line': 0, 'character': 1},
            },
        }
    ]
if args.hover_name:
    handlers['textDocument/hover'] = lambda i, p: {
        'contents': {'kind': 'markdown', 'value': args.name}
    }
if args.command:
    capabilities['executeCommandProvider'] = {'commands': [args.command]}
    handlers['workspace/executeCommand'] = lambda i, p: args.name


def ask_then_die(_id, _params, send):
    send(
        {
            'jsonrpc': '2.0',
            'id': 'cfg-1',
            'method': 'workspace/configuration',
            'params': {'items': [{'section': 'toy'}]},
        }
    )
    os._exit(6)


run_toy_server(
    name=args.name,
    capabilities=capabilities,
    request_handlers=handlers,
    raw_request_handlers=(
        {'textDocument/hover': ask_then_die} if args.ask_then_die else None
    ),
    opts=args,
)
