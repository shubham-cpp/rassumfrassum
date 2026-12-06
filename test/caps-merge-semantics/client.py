#!/usr/bin/env python
"""
Advertise exactly what is routed (SPEC-RA §5): false+true -> true,
false only -> absent, resolveProvider any, trigger characters unioned
in rank order, codeActionKinds omitted when a target is kind-less,
no workDoneProgress anywhere; a shared command runs on the
higher-ranked server.  The caps are written to $OUT.
"""

import asyncio
import json
import os
import pathlib

from rassumfrassum.test2 import LspTestEndpoint, log


def walk(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from walk(v)


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    caps = init['result']['capabilities'] if 'result' in init else init
    caps = caps.get('capabilities', caps)

    assert caps['definitionProvider'] is True, caps
    assert 'referencesProvider' not in caps, caps
    assert caps['completionProvider'] == {
        'triggerCharacters': ['.', ':'],
        'resolveProvider': True,
        'allCommitCharacters': ['('],
    }, caps
    assert caps['codeActionProvider'] is True, caps
    # signatureHelp is FIRST over both: the union, in rank order
    assert caps['signatureHelpProvider'] == {'triggerCharacters': ['(', ',']}
    assert caps['renameProvider'] == {'prepareProvider': True}, caps
    assert caps['executeCommandProvider'] == {'commands': ['a', 'b', 'c']}
    # s2's alone: inlayHint fans out (resolveProvider any)
    assert caps['inlayHintProvider'] == {'resolveProvider': True}, caps
    assert caps['textDocumentSync'] == {
        'openClose': True,
        'willSave': True,
        'change': 2,
    }, caps
    assert 'workDoneProgress' not in set(walk(caps)), caps
    # Both offer 'b': the higher-ranked s1 runs it, even when s2's
    # initialize reply came first
    req = await client.request('workspace/executeCommand', {'command': 'b'})
    got = await client.read_response(req)
    assert got['result'] == 's1', got
    # A secondary-only colorProvider is advertised and routed there
    assert caps['colorProvider'] is True, caps
    req = await client.request(
        'textDocument/documentColor',
        {'textDocument': {'uri': 'file:///tmp/a.py'}},
    )
    got = await client.read_response(req)
    assert got['result'] == ['s2'], got
    pathlib.Path(os.environ['OUT']).write_text(
        json.dumps(caps, sort_keys=True), encoding='utf-8'
    )
    log('client', 'capabilities merged by rule')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
