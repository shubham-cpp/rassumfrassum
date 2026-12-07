#!/usr/bin/env python
"""A fanned-out pull: no resultId reaches the client when one of two
servers errors, no previousResultId reaches the servers, and a server
answering 'unchanged' keeps its last diagnostics in the merge."""

from test2 import LspTestEndpoint, log, run_client

URI = 'file:///tmp/a.py'


async def pull(client, **extra):
    msg = await client.ask(
        'textDocument/diagnostic', {'textDocument': {'uri': URI}, **extra}
    )
    assert 'error' not in msg, msg
    return msg['result']


def messages(report):
    return sorted(d['message'] for d in report['items'])


async def main():
    client = await LspTestEndpoint.start()
    await client.did_open(URI, 'x = 1\n')

    # s2 errors: s1's answer alone, but not its resultId
    got = await pull(client)
    assert 'resultId' not in got, got
    assert messages(got) == ['s1 pull 1 prev=None'], got

    # A previousResultId cannot mean anything to both servers
    got = await pull(client, previousResultId='s1-1')
    assert 'resultId' not in got, got
    assert messages(got) == [
        's1 pull 2 prev=None',
        's2 pull 2 prev=None',
    ], got

    # s2 says 'unchanged': its last diagnostics stay
    got = await pull(client)
    assert got['kind'] == 'full' and 'resultId' not in got, got
    assert messages(got) == [
        's1 pull 3 prev=None',
        's2 pull 2 prev=None',
    ], got

    log('client', 'fanned-out pulls keep resultIds to themselves')
    await client.byebye()


run_client(main)
