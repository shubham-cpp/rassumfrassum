#!/usr/bin/env python
"""A Kate-like client (commitCharactersSupport, no itemDefaults) gets
one CompletionList with each server's defaults on its own items."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

R = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 2}}


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize(
        {
            'textDocument': {
                'completion': {
                    'completionItem': {'commitCharactersSupport': True}
                }
            }
        }
    )
    cp = init['result']['capabilities']['completionProvider']
    assert cp['allCommitCharacters'] == ['.'], cp  # s1's, the top rank
    req = await client.request(
        'textDocument/completion',
        {
            'textDocument': {'uri': 'file:///tmp/a.py'},
            'position': {'line': 0, 'character': 2},
        },
    )
    got = (await client.read_response(req))['result']
    assert isinstance(got, dict), got
    assert 'itemDefaults' not in got and 'applyKind' not in got, got
    assert got['isIncomplete'] is True, got
    items = got['items']
    assert [i['label'] for i in items] == ['a1', 'a2', 'b1'], items
    a1, a2, b1 = items
    assert a1['textEdit'] == {'range': R, 'newText': 'a1'}, a1
    assert a2['textEdit'] == {'range': R, 'newText': 'A2'}, a2
    assert a1['commitCharacters'] == ['('], a1
    assert a2['commitCharacters'] == ['(', ')'], a2  # applyKind Merge
    assert 'textEdit' not in b1, b1
    assert b1['commitCharacters'] == [';'], b1  # s2's allCommitCharacters
    # itemDefaults.data reached s1's items only
    for item, want in ((a1, 's1:{"d": 1}'), (b1, 's2:null')):
        req = await client.request('completionItem/resolve', item)
        res = (await client.read_response(req))['result']
        assert res['detail'] == want, res
    log('client', 'completion merged, defaults materialised per source')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
