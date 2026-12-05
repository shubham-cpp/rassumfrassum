#!/usr/bin/env python
"""Server for server-label-dict-entries.

Reports serverInfo.name = --name.  After 'initialized' it notifies
'test/initOpts' with its initializationOptions and asks for
workspace/configuration, whose result it notifies as 'test/config'.
didChangeConfiguration settings are notified as 'test/didChange'.
"""

import argparse
import asyncio

from rassumfrassum.json import read_message, write_message
from rassumfrassum.stdio import create_stdin_reader, create_stdout_writer
from rassumfrassum.test2 import log

parser = argparse.ArgumentParser()
parser.add_argument('--name', required=True)
args = parser.parse_args()

CONFIG_REQ_ID = 999


async def main():
    reader = await create_stdin_reader()
    writer = await create_stdout_writer()
    init_opts = None

    async def send(msg):
        await write_message(writer, {'jsonrpc': '2.0', **msg})

    async def report(kind, value):
        await send(
            {
                'method': f'test/{kind}',
                'params': {'server': args.name, 'value': value},
            }
        )

    while (msg := await read_message(reader)) is not None:
        method, msg_id = msg.get('method'), msg.get('id')
        params = msg.get('params') or {}
        if method == 'initialize':
            init_opts = params.get('initializationOptions')
            await send(
                {
                    'id': msg_id,
                    'result': {
                        'capabilities': {},
                        'serverInfo': {'name': args.name, 'version': '1.0'},
                    },
                }
            )
        elif method == 'shutdown':
            await send({'id': msg_id, 'result': None})
            break
        elif method == 'initialized':
            await report('initOpts', init_opts)
            await send(
                {
                    'id': CONFIG_REQ_ID,
                    'method': 'workspace/configuration',
                    'params': {'items': [{'section': 'x'}]},
                }
            )
        elif method == 'workspace/didChangeConfiguration':
            await report('didChange', params.get('settings'))
        elif method is None and msg_id == CONFIG_REQ_ID:
            await report('config', (msg.get('result') or [None])[0])
    log(args.name, 'stopped')


asyncio.run(main())
