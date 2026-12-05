#!/usr/bin/env python
"""
No target, or only empty answers, gives exactly EMPTY[method]
(SPEC-RA §4, Behaviour changes 5): never -32601, never a bare null
where the method has a non-null EMPTY.
"""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/a.py'
DOC = {'textDocument': {'uri': URI}}
POS = {**DOC, 'position': {'line': 0, 'character': 0}}
RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 0, 'character': 0},
}

WANT = {
    'textDocument/completion': (POS, {'isIncomplete': False, 'items': []}),
    'textDocument/codeAction': (
        {**DOC, 'range': RANGE, 'context': {'diagnostics': []}},
        [],
    ),
    'textDocument/references': (
        {**POS, 'context': {'includeDeclaration': True}},
        [],
    ),
    'textDocument/diagnostic': (DOC, {'kind': 'full', 'items': []}),
    'textDocument/hover': (POS, None),
}


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'languageId': 'python',
                'version': 1,
                'text': 'x = 1\n',
            }
        },
    )
    for method, (params, want) in WANT.items():
        got = await client.read_response(await client.request(method, params))
        assert 'error' not in got, (method, got)
        assert got['result'] == want, (method, got)
    log('client', f'{os.environ["MODE"]}: EMPTY rows')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
