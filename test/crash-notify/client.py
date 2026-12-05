#!/usr/bin/env python
"""
s2 dies on didSave: exact Warning showMessage and logMessage (§5).
$STDERR_LINE is what s2 wrote last to stderr, or empty.
"""

import asyncio
import os
import re

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/crash.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify('textDocument/didSave', {'textDocument': {'uri': URI}})
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), timeout=10
    )
    logged = await asyncio.wait_for(
        client.read_notification('window/logMessage'), timeout=10
    )
    want = (
        '[rass] s2 stopped (exit code 3); other servers are unaffected. '
        'Restart the language server to bring it back.'
    )
    assert shown == {'type': 2, 'message': want}, shown
    assert logged['type'] == 2, logged
    pattern = re.escape('[rass] s2 stopped (exit code 3) after ') + (
        r'\d+(\.\d+)?'
    )
    pattern += re.escape(' s and stays stopped for this session.')
    if line := os.environ.get('STDERR_LINE'):
        pattern += re.escape(' Last stderr: ' + line[:200])
    assert re.fullmatch(pattern, logged['message']), logged['message']
    log('client', 'got both warnings')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
