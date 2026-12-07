#!/usr/bin/env python
"""
executeCommand: s2 answers initialize first, yet shared.cmd reaches
s1 (rank wins); the advertised list is deduped; once s2's resolved
item carries shared.cmd it reaches s2; an unknown command is null.
"""

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/a.py'


async def run(client, cmd):
    msg = await client.ask(
        'workspace/executeCommand', {'command': cmd}, timeout=10
    )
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

    await client.did_open(URI, 'g\n')
    pos = {'line': 0, 'character': 1}
    got = await client.ask(
        'textDocument/completion',
        {'textDocument': {'uri': URI}, 'position': pos},
        timeout=10,
    )
    res = got['result']
    item = (res['items'] if isinstance(res, dict) else res)[0]
    done = (await client.ask('completionItem/resolve', item, timeout=10))[
        'result'
    ]
    assert done['command']['command'] == 'shared.cmd', done
    assert await run(client, 'shared.cmd') == 's2 ran shared.cmd'
    log('client', 'the emitter of a resolved command gets it')
    await client.byebye()


run_client(main)
