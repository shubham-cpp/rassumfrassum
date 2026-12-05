#!/usr/bin/env python
"""Client for message-attribution.  argv[1] is the comma-separated
server names; argv[2] is 'prefixed' or 'plain'."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log

NAMES = sys.argv[1].split(',')
PREFIXED = sys.argv[2] == 'prefixed'
KINDS = (
    'window/logMessage',
    '$/logTrace',
    'window/showMessage',
    'window/showMessageRequest',
)


def want(name):
    return f'[{name}] hello' if PREFIXED else 'hello'


async def main():
    client = await LspTestEndpoint.create()
    await client.initialize()
    seen: dict[str, list[str]] = {k: [] for k in KINDS}
    requests = []
    replies = {}
    while sum(len(v) for v in seen.values()) < len(KINDS) * len(NAMES) or len(
        replies
    ) < len(NAMES):
        msg = await client.read_message()
        method, params = msg.get('method'), msg.get('params') or {}
        if str(params.get('message', '')).startswith('[rass] '):
            continue  # rass's own (a dropped optional), not forwarded
        if method in KINDS:
            seen[method].append(params['message'])
            if method in ('window/logMessage', 'window/showMessage'):
                assert params['type'] == 5, f'type changed: {msg}'
            if method == '$/logTrace':
                assert params.get('verbose') == 'v', f'verbose changed: {msg}'
            if method == 'window/showMessageRequest':
                title = params['actions'][0]['title']
                assert title.startswith('ok-'), f'actions changed: {msg}'
                if PREFIXED:
                    # The prefix names the server that asked
                    assert params['message'] == want(title[3:]), msg
                requests.append(msg['id'])
                await client.respond(msg['id'], params['actions'][0])
        elif method == 'custom/gotReply':
            # The reply reached the server that asked
            assert params['result'] == {'title': f"ok-{params['server']}"}, (
                params
            )
            replies[params['server']] = params['result']
    for kind, texts in seen.items():
        assert sorted(texts) == sorted(want(n) for n in NAMES), (
            f'{kind}: {texts}'
        )
    assert sorted(replies) == sorted(NAMES), replies
    log('client', f'attribution ok: {seen}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
