#!/usr/bin/env python
"""Nothing arrives before 'initialize'; after it, one Warning naming
the skipped optional server 'linter'; hover still works."""

import asyncio
import json
import os

from rassumfrassum.test2 import LspTestEndpoint, log


async def main():
    client = await LspTestEndpoint.create()
    try:
        early = await client.read_message(int(os.environ['DELAY_MS']) / 1000)
        raise AssertionError(f'before initialize: {early}')
    except asyncio.TimeoutError:
        pass
    await client.initialize()
    shown = await asyncio.wait_for(
        client.read_notification('window/showMessage'), 10
    )
    text = shown['message']
    assert shown['type'] == 2, shown
    assert text.startswith(
        "[rass] linter (optional) was not started: cannot launch server 'linter'"
    ), text
    # Not the whole PATH value: too long for a popup
    assert text.endswith("'no-such-rass-linter' not found in PATH"), text
    req_id = await client.request(
        'textDocument/hover',
        {
            'textDocument': {'uri': 'file:///tmp/opt.py'},
            'position': {'line': 0, 'character': 0},
        },
    )
    resp = await asyncio.wait_for(client.read_response(req_id), 10)
    assert 's1' in json.dumps(resp.get('result')), resp
    # Once
    more = [
        m
        for m in client.drain_inbox()
        if m.get('method') == 'window/showMessage'
    ]
    assert not more, more
    await client.assert_no_message_pending(0.3)
    log('client', f'shown: {text}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
