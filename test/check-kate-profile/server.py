#!/usr/bin/env python
"""Server for check-kate-profile.  Records to $CHECK_KP_RECORD what it
receives (initialize params, the methods and ids of the rest) and the
replies to four server->client requests it sends after initialized."""

import asyncio
import json
import os

from rassumfrassum.json import read_message, write_message
from rassumfrassum.stdio import create_stdin_reader, create_stdout_writer

RECORD = os.environ['CHECK_KP_RECORD']
ASKS = {
    'r1': ('workspace/semanticTokens/refresh', None),
    'r2': ('workspace/diagnostic/refresh', None),
    'r3': ('window/workDoneProgress/create', {'token': 'tok'}),
    'r4': (
        'window/showMessageRequest',
        {'type': 3, 'message': 'pick', 'actions': [{'title': 'A'}]},
    ),
}


def record(obj):
    with open(RECORD, 'a', encoding='utf-8') as f:
        f.write(json.dumps(obj) + '\n')


async def main():
    reader = await create_stdin_reader()
    writer = await create_stdout_writer()

    async def send(msg):
        await write_message(writer, {'jsonrpc': '2.0', **msg})

    while (msg := await read_message(reader)) is not None:
        method, msg_id = msg.get('method'), msg.get('id')
        if method == 'initialize':
            record({'initialize': msg.get('params')})
            info = {'name': 'kp', 'version': '1'}
            caps = {'textDocumentSync': 1}
            await send(
                {
                    'id': msg_id,
                    'result': {'capabilities': caps, 'serverInfo': info},
                }
            )
            continue
        if method is not None:
            record({'method': method, 'has_id': 'id' in msg})
        if method == 'shutdown':
            await send({'id': msg_id, 'result': None})
        elif method == 'exit':
            return
        elif method == 'initialized':
            for rid, (m, params) in ASKS.items():
                ask = {'id': rid, 'method': m}
                if params is not None:
                    ask['params'] = params
                await send(ask)
        elif method is None and msg_id in ASKS:
            record(
                {
                    'reply': msg_id,
                    'msg': {
                        k: v for k, v in msg.items() if k in ('result', 'error')
                    },
                }
            )


asyncio.run(main())
