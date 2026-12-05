#!/usr/bin/env python
"""Server for check-config-sections.  After initialized it asks
workspace/configuration for ['', 'a.b', 'c']; if an answer is null it
logs a warning, then an error naming them (as a server missing its
settings would).  --record
FILE: append each answer and didChangeConfiguration, as JSON lines."""

import argparse
import asyncio
import json

from rassumfrassum.json import read_message, write_message
from rassumfrassum.stdio import create_stdin_reader, create_stdout_writer

parser = argparse.ArgumentParser()
parser.add_argument('--record', required=True)
args = parser.parse_args()


def record(obj):
    with open(args.record, 'a', encoding='utf-8') as f:
        f.write(json.dumps(obj) + '\n')


async def main():
    reader = await create_stdin_reader()
    writer = await create_stdout_writer()

    async def send(msg):
        await write_message(writer, {'jsonrpc': '2.0', **msg})

    while (msg := await read_message(reader)) is not None:
        method, msg_id = msg.get('method'), msg.get('id')
        if method == 'initialize':
            info = {'name': 'cfg', 'version': '1'}
            await send(
                {
                    'id': msg_id,
                    'result': {'capabilities': {}, 'serverInfo': info},
                }
            )
        elif method == 'shutdown':
            await send({'id': msg_id, 'result': None})
        elif method == 'exit':
            return
        elif method == 'initialized':
            items = [{'section': s} for s in ('', 'a.b', 'c')]
            await send(
                {
                    'id': 'cfg',
                    'method': 'workspace/configuration',
                    'params': {'items': items},
                }
            )
        elif method == 'workspace/didChangeConfiguration':
            record({'didChangeConfiguration': msg.get('params')})
        elif method is None and msg_id == 'cfg':
            result = msg.get('result')
            record({'answer': result})
            nulls = [i for i, r in enumerate(result or []) if r is None]
            for t, text in (
                (2, 'CHECK-CS-WARN'),
                (1, f'CHECK-CS-NULL {nulls}'),
            ):
                if nulls:
                    await send(
                        {
                            'method': 'window/logMessage',
                            'params': {'type': t, 'message': text},
                        }
                    )


asyncio.run(main())
