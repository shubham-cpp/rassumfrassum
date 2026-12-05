#!/usr/bin/env python
"""Client for pipelined-hover-didchange: hover, didChange and a fan-out
definition, written back to back, 20 times in one session."""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

N = 20


def uri(i):
    return f'file:///tmp/rass-pipelined/f{i}.py'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    for i in range(N):
        doc = {'uri': uri(i)}
        await client.notify(
            'textDocument/didOpen',
            {
                'textDocument': {
                    **doc,
                    'languageId': 'python',
                    'version': 1,
                    'text': '',
                }
            },
        )
        pos = {'textDocument': doc, 'position': {'line': 0, 'character': 0}}
        hover = await client.request('textDocument/hover', pos)
        await client.notify(
            'textDocument/didChange',
            {
                'textDocument': {**doc, 'version': 2},
                'contentChanges': [{'text': 'x'}],
            },
        )
        definition = await client.request('textDocument/definition', pos)
        h = await client.read_response(hover)
        seen = h['result']['contents']['value']
        assert seen == '0', f'iteration {i}: hover saw {seen} didChange'
        await client.read_response(definition)
    log('client', f'{N} iterations: hover never saw the later didChange')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
