#!/usr/bin/env python
"""Hover replies from two servers, merged per SPEC-RA §3; $FORMAT is
the client's hover.contentFormat."""

import asyncio
import os

from rassumfrassum.test2 import LspTestEndpoint, log

MD = os.environ['FORMAT'] == 'markdown'
RULE = '\n\n---\n\n'
R = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 2}}


async def hover(client, line):
    params = {
        'textDocument': {'uri': 'file:///tmp/a.py'},
        'position': {'line': line, 'character': 0},
    }
    return await client.read_response(
        await client.request('textDocument/hover', params)
    )


async def main():
    client = await LspTestEndpoint.create()
    fmt = ['markdown', 'plaintext'] if MD else ['plaintext']
    await client.initialize({'textDocument': {'hover': {'contentFormat': fmt}}})
    kind = 'markdown' if MD else 'plaintext'

    # s1 answers last; its block still comes first
    got = (await hover(client, 0))['result']
    assert got == {
        'contents': {'kind': kind, 'value': f'**s1**{RULE}**s2**'}
    }, got
    # The same text twice: one block, s1's payload as it sent it
    got = (await hover(client, 1))['result']
    assert got == {
        'contents': {'kind': 'markdown', 'value': 'same'},
        'range': R,
    }, got
    got = await hover(client, 2)
    assert 'error' not in got and got['result'] is None, got
    got = await hover(client, 3)
    assert isinstance(got['error']['code'], int) and 'result' not in got, got
    # One non-null: byte-identical
    got = (await hover(client, 4))['result']
    assert got == {'contents': ['odd', ''], 'x-extra': 1}, got
    got = (await hover(client, 5))['result']
    if MD:
        want = f'a\\*b{RULE}```py\nx: int\n```'
    else:
        want = f'a*b{RULE}x: int'
    assert got == {'contents': {'kind': kind, 'value': want}, 'range': R}, got
    log('client', f'{kind}: hovers merged')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
