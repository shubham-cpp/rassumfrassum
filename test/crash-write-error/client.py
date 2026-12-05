#!/usr/bin/env python
"""
s2 closes its stdin on didSave; writes to it fail from then on.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify('textDocument/didSave', {'textDocument': {'uri': URI}})
    pos = {
        'textDocument': {'uri': URI},
        'position': {'line': 0, 'character': 0},
    }
    # Once s2 has closed its stdin, the next write to it fails
    await asyncio.sleep(0.5)
    for version in (2, 3):
        await client.notify(
            'textDocument/didChange',
            {
                'textDocument': {'uri': URI, 'version': version},
                'contentChanges': [{'text': f'x{version}\n'}],
            },
        )
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    assert shown['type'] == 2, shown
    want = '[rass] s2 stopped (write failed: '
    assert shown['message'].startswith(want), shown
    req_id = await client.request('textDocument/hover', pos)
    hover = await asyncio.wait_for(client.read_response(req_id), timeout=10)
    assert hover.get('result'), hover
    log('client', f'Warning: {shown["message"]}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
