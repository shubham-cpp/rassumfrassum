#!/usr/bin/env python
"""codeLens/resolve and documentLink/resolve must return a CodeLens or
DocumentLink, never null: when no server answers before the request
deadline, or a logic override routes the request to nobody, rass
echoes the request's params (SPEC-response-aggregation §4)."""

import asyncio

from test2 import LspTestEndpoint, log

RANGE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 0, 'character': 3},
}
ITEMS = {
    'codeLens/resolve': {'range': RANGE, 'data': {'n': 1}},
    'documentLink/resolve': {
        'range': RANGE,
        'target': 'file:///tmp/x',
        'data': {'n': 2},
    },
}


async def resolved(client, items):
    """Send ITEMS' requests at once, then check each reply."""
    reqs = [(await client.request(m, p), m, p) for m, p in items.items()]
    for req, method, params in reqs:
        resp = await asyncio.wait_for(client.read_response(req), 30)
        assert resp.get('result') == params, (method, resp)


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    # The deadline: the silent server never answers
    await resolved(client, ITEMS)
    log('client', 'deadline echoes ok')
    # The logic's override routes them to nobody
    await resolved(
        client, {m: {**p, 'data': {'nobody': True}} for m, p in ITEMS.items()}
    )
    log('client', 'override echoes ok')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
