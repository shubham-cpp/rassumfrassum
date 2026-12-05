#!/usr/bin/env python
"""
executeCommand: s2 answers initialize first, yet shared.cmd reaches
s1 (rank wins); the advertised list is deduped; once s2's resolved
item carries shared.cmd it reaches s2; an unknown command is null.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

URI = 'file:///tmp/a.py'


async def ask(client, method, params):
    req_id = await client.request(method, params)
    return await asyncio.wait_for(client.read_response(req_id), timeout=10)


async def run(client, cmd):
    msg = await ask(client, 'workspace/executeCommand', {'command': cmd})
    return msg['result']


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    cmds = init['result']['capabilities']['executeCommandProvider']['commands']
    assert cmds == ['shared.cmd', 's1.only', 's2.only'], cmds
    assert await run(client, 'shared.cmd') == 's1 ran shared.cmd'
    assert await run(client, 's2.only') == 's2 ran s2.only'
    assert await run(client, 'nobody.has') is None
    log('client', 'seeded by rank, deduped, unmapped is null')

    await client.notify(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': URI,
                'languageId': 'python',
                'version': 1,
                'text': 'g\n',
            }
        },
    )
    pos = {'line': 0, 'character': 1}
    got = await ask(
        client,
        'textDocument/completion',
        {'textDocument': {'uri': URI}, 'position': pos},
    )
    res = got['result']
    item = (res['items'] if isinstance(res, dict) else res)[0]
    done = (await ask(client, 'completionItem/resolve', item))['result']
    assert done['command']['command'] == 'shared.cmd', done
    assert await run(client, 'shared.cmd') == 's2 ran shared.cmd'
    log('client', 'the emitter of a resolved command gets it')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
