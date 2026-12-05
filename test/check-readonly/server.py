#!/usr/bin/env python
"""Server for check-readonly.  Records its cwd and initialize rootUri;
after didOpen asks workspace/applyEdit (edit a.py, create new.txt) and
workspace/workspaceFolders, and records each reply to $CHECK_RO_RECORD."""

import asyncio
import json
import os

from rassumfrassum.json import read_message, write_message
from rassumfrassum.stdio import create_stdin_reader, create_stdout_writer

RECORD = os.environ['CHECK_RO_RECORD']


def record(obj):
    with open(RECORD, 'a', encoding='utf-8') as f:
        f.write(json.dumps(obj) + '\n')


async def main():
    reader = await create_stdin_reader()
    writer = await create_stdout_writer()

    async def send(msg):
        await write_message(writer, {'jsonrpc': '2.0', **msg})

    record({'cwd': os.getcwd()})
    while (msg := await read_message(reader)) is not None:
        method, msg_id = msg.get('method'), msg.get('id')
        params = msg.get('params') or {}
        if method == 'initialize':
            record({'rootUri': params.get('rootUri')})
            caps = {'textDocumentSync': 1}
            info = {'name': 'ro', 'version': '1'}
            await send(
                {
                    'id': msg_id,
                    'result': {'capabilities': caps, 'serverInfo': info},
                }
            )
        elif method == 'shutdown':
            await send({'id': msg_id, 'result': None})
        elif method == 'exit':
            return
        elif method == 'textDocument/didOpen':
            uri = params['textDocument']['uri']
            new = uri.rsplit('/', 1)[0] + '/new.txt'
            rng = {
                'start': {'line': 0, 'character': 0},
                'end': {'line': 0, 'character': 3},
            }
            edit = {
                'documentChanges': [
                    {
                        'textDocument': {'uri': uri, 'version': None},
                        'edits': [{'range': rng, 'newText': 'XXX'}],
                    },
                    {'kind': 'create', 'uri': new},
                ]
            }
            await send(
                {
                    'id': 'edit',
                    'method': 'workspace/applyEdit',
                    'params': {'label': 'Rename', 'edit': edit},
                }
            )
            await send(
                {'id': 'folders', 'method': 'workspace/workspaceFolders'}
            )
        elif method is None and msg_id in ('edit', 'folders'):
            record({msg_id: msg.get('result', msg.get('error'))})


asyncio.run(main())
