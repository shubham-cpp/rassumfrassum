#!/usr/bin/env python
"""
'rass' overlays keyed by an explicit server name ('^alpha$') reach that
server only, also after it reports serverInfo.name 's1'.  A key for the
reported name ('^s2$') matches once the server has reported it.
"""

import asyncio

from rassumfrassum.test2 import LspTestEndpoint, log

OVERLAY = {
    'common': 'c',
    'rass': {'^alpha$': {'who': 'alpha'}, '^s2$': {'who': 's2'}},
}
GENERIC = {'common': 'c'}


async def collect(client, kind):
    got = {}
    for _ in range(2):
        params = await asyncio.wait_for(
            client.read_notification(f'test/{kind}'), timeout=5
        )
        got[params['server']] = params['value']
    log('client', f'{kind}: {got}')
    return got


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize(initializationOptions=OVERLAY)

    # Before initialize, s2 is only 'python...': no '^s2$' match yet
    init_opts = await collect(client, 'initOpts')
    assert init_opts['s1'] == {**GENERIC, 'who': 'alpha'}, init_opts
    assert init_opts['s2'] == GENERIC, init_opts

    for _ in range(2):
        req_id, _ = await client.read_request('workspace/configuration')
        await client.respond(req_id, [OVERLAY])
    config = await collect(client, 'config')
    assert config['s1'] == {**GENERIC, 'who': 'alpha'}, config
    assert config['s2'] == {**GENERIC, 'who': 's2'}, config

    await client.notify(
        'workspace/didChangeConfiguration', {'settings': OVERLAY}
    )
    changed = await collect(client, 'didChange')
    assert changed['s1'] == {**GENERIC, 'who': 'alpha'}, changed
    assert changed['s2'] == {**GENERIC, 'who': 's2'}, changed

    log('client', 'All assertions passed')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
