#!/usr/bin/env python
"""s2 registers watchers "w" and dies on didSave.  With
$DYNAMIC=1 the client advertised watcher dynamicRegistration and gets
client/unregisterCapability for "1:w"; with DYNAMIC=0 (Kate) it gets
none (SPEC-crash-isolation §2 #8)."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/unreg.py'
UNREG = 'client/unregisterCapability'


async def main():
    dynamic = os.environ['DYNAMIC'] == '1'
    client = await LspTestEndpoint.create()
    caps = {
        'workspace': {'didChangeWatchedFiles': {'dynamicRegistration': dynamic}}
    }
    await client.initialize(capabilities=caps)
    await client.notify(
        'test/register',
        {'s2': [{'id': 'w', 'watchers': [{'globPattern': '*.py'}]}]},
    )
    req_id, params = await asyncio.wait_for(
        client.read_request('client/registerCapability'), timeout=10
    )
    assert [r['id'] for r in params['registrations']] == ['1:w'], params
    await client.respond(req_id, None)
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': 'x\n'}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await client.notify('textDocument/didSave', {'textDocument': {'uri': URI}})
    if dynamic:
        req_id, params = await asyncio.wait_for(
            client.read_request(UNREG), timeout=10
        )
        ids = [(u['id'], u['method']) for u in params['unregisterations']]
        assert ids == [('1:w', 'workspace/didChangeWatchedFiles')], params
        await client.respond(req_id, None)
        log('client', f'unregistered {ids}')
    await asyncio.wait_for(
        client.read_notification('window/logMessage'), timeout=10
    )
    stray = [m for m in client.drain_inbox() if m.get('method') == UNREG]
    assert not stray, stray
    # The unregister, if any, comes after the logMessage
    await client.assert_no_message_pending(1.0)
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
