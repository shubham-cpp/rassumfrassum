#!/usr/bin/env python3
"""
Ruff's F401 quick fix needs the diagnostic's data, which Kate drops
when it echoes the diagnostic; rass restores it by fingerprint.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

ROOT = '/tmp/rass-ruff-kate'
URI = f'file://{ROOT}/hello.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize(capabilities={}, rootUri=f'file://{ROOT}')
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'version': 1,
                'languageId': 'python',
                'text': 'import os\n',
            }
        },
    )
    f401 = None
    while f401 is None:
        note = await asyncio.wait_for(
            client.read_notification('textDocument/publishDiagnostics'), 20
        )
        f401 = next(
            (d for d in note['diagnostics'] if d.get('code') == 'F401'), None
        )
    log(client.name, f'got {f401}')
    kate = {
        k: f401[k]
        for k in ('range', 'severity', 'message', 'source')
        if k in f401
    }
    kate['code'] = str(f401['code'])
    req_id = await client.request(
        'textDocument/codeAction',
        {
            'textDocument': {'uri': URI},
            'range': f401['range'],
            'context': {'diagnostics': [kate]},
        },
    )
    resp = await asyncio.wait_for(client.read_response(req_id), 20)
    titles = [a.get('title') for a in resp['result'] or []]
    log(client.name, f'offered {titles}')
    fix = 'Ruff (F401): Remove unused import'
    assert any(t.startswith(fix) for t in titles), titles
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
