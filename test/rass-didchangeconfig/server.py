#!/usr/bin/env python
"""Server for rass-didchangeconfig test.

Echoes the settings of each workspace/didChangeConfiguration it gets
back to the client in a custom/echo notification.
"""

import argparse
import asyncio

from rassumfrassum.json import read_message, write_message
from rassumfrassum.stdio import create_stdin_reader, create_stdout_writer
from rassumfrassum.test2 import log

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()


async def main():
    reader = await create_stdin_reader()
    writer = await create_stdout_writer()
    log(args.name, 'Started!')

    async def send(msg):
        await write_message(writer, msg)

    while True:
        msg = await read_message(reader)
        if msg is None:
            break
        method = msg.get('method')
        msg_id = msg.get('id')
        if method == 'initialize':
            await send(
                {
                    'jsonrpc': '2.0',
                    'id': msg_id,
                    'result': {
                        'capabilities': {},
                        'serverInfo': {'name': args.name, 'version': '1.0'},
                    },
                }
            )
        elif method == 'shutdown':
            await send({'jsonrpc': '2.0', 'id': msg_id, 'result': None})
            break
        elif method == 'workspace/didChangeConfiguration':
            settings = (msg.get('params') or {}).get('settings')
            await send(
                {
                    'jsonrpc': '2.0',
                    'method': 'custom/echo',
                    'params': {'server': args.name, 'settings': settings},
                }
            )


asyncio.run(main())
