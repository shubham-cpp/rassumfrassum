#!/usr/bin/env python
"""FIRST over two servers: the first non-empty answer by rank, sent
as soon as every higher-ranked server has answered."""

import asyncio
import os
import time

from rassumfrassum.test2 import LspTestEndpoint, log

BOUND = int(os.environ['BOUND_MS']) / 1000
SIG = 'textDocument/signatureHelp'
HL = 'textDocument/documentHighlight'


async def ask(client, method, line, trigger=None):
    params = {
        'textDocument': {'uri': 'file:///tmp/a.py'},
        'position': {'line': line, 'character': 0},
    }
    if trigger:
        params['context'] = {
            'triggerKind': 2,
            'triggerCharacter': trigger,
            'isRetrigger': False,
        }
    t0 = time.monotonic()
    resp = await client.read_response(await client.request(method, params))
    took = time.monotonic() - t0
    assert 'result' in resp, resp
    return resp['result'], took


def who(method, result):
    if method == SIG:
        return result['signatures'][0]['label']
    return f"s{result[0]['range']['start']['line']}"


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    # signatureHelpProvider: the union of both servers' characters
    sh = init['result']['capabilities']['signatureHelpProvider']
    assert sh == {'triggerCharacters': ['('], 'retriggerCharacters': ['<']}, sh
    for m in (SIG, HL):
        got, _ = await ask(client, m, 0)
        assert who(m, got) == 's2', (m, got)
        got, _ = await ask(client, m, 1)
        assert who(m, got) == 's1', (m, got)
        got, took = await ask(client, m, 2)
        assert who(m, got) == 's1', (m, got)
        # s2 never answers: no waiting for it (the bound is 3000 ms)
        assert took < BOUND, (m, took)
        got, _ = await ask(client, m, 5)
        assert who(m, got) == 's2', (m, got)
    got, _ = await ask(client, SIG, 3, '<')
    assert who(SIG, got) == 's2', got
    got, _ = await ask(client, SIG, 4, '#')
    assert who(SIG, got) == 's1', got
    log('client', 'first non-empty by rank, stragglers cancelled')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
