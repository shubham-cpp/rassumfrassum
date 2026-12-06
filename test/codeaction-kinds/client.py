#!/usr/bin/env python
"""Code-action kinds (SC 6).  Request side: `only` reaches the kind's
targets, minus targets whose advertised codeActionKinds miss it.
Response side: an unfiltered request drops s1's source.* actions and
keeps its quickfix (also as the single responder); kept actions carry
`$rass` tokens, dropped ones are never stashed, resolve reaches the
originator; advertised codeActionKinds are filtered."""

import asyncio
import os
import sys

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), '..', 'route-named-format')
)
from routekit import R0, URI, ask, methods, open_doc

from rassumfrassum.test2 import LspTestEndpoint

CA = 'textDocument/codeAction'
MODE = os.environ.get('ROUTE_MODE', 'full')


def params(only=None):
    ctx = {'diagnostics': []}
    if only is not None:
        ctx['only'] = only
    return {'textDocument': {'uri': URI}, 'range': R0, 'context': ctx}


def calls():
    return [methods(s).count(CA) for s in ('s1', 's2', 's3', 's4')]


async def respond(client, want):
    """An unfiltered request answers WANT (titles); each action holds
    only a `$rass` token.  Tokens are consecutive: dropped actions were
    never stashed, so they cannot be resolved."""
    got = await ask(client, CA, params())
    assert sorted(a['title'] for a in got) == sorted(want), got
    for a in got:
        assert list(a['data']) == ['$rass'], a
    tokens = sorted(a['data']['$rass'] for a in got)
    assert tokens == list(range(tokens[0], tokens[0] + len(want))), got
    return {a['title']: a for a in got}


async def resolve(client, action, label):
    n = methods(label).count('codeAction/resolve')
    got = await ask(client, 'codeAction/resolve', action)
    assert got['title'] == action['title'], got
    assert methods(label).count('codeAction/resolve') == n + 1, label
    for other in ('s1', 's2', 's3', 's4'):
        if other != label:
            assert 'codeAction/resolve' not in methods(other), other


async def full(client, init):
    kinds = init['result']['capabilities']['codeActionProvider'][
        'codeActionKinds'
    ]
    assert sorted(kinds) == sorted(
        [
            'source.fixAll',
            'source.organizeImports',
            'quickfix',
            'refactor.extract',
        ]
    ), kinds  # source.s1only is s1's only, and s1 is not a source target

    # Request side: only source.organizeImports -> s2; s3 is a target
    # of 'source' but advertises only quickfix
    await ask(client, CA, params(['source.organizeImports']))
    assert calls() == [0, 1, 0, 0], calls()
    # A kind no key covers: T('*') is RA's default (every candidate),
    # still overlap-filtered: only s4 advertises a refactor kind
    await ask(client, CA, params(['refactor']))
    assert calls() == [0, 1, 0, 1], calls()
    await ask(client, CA, params(['quickfix']))
    assert calls() == [1, 2, 1, 1], calls()

    # Response side
    got = await respond(
        client,
        [
            's1 quickfix',
            's2 source.fixAll',
            's2 source.organizeImports',
            's2 quickfix',
            's3 quickfix',
            's4 refactor.extract',
        ],
    )
    assert calls() == [2, 3, 2, 2], calls()
    await resolve(client, got['s2 source.fixAll'], 's2')


async def single(client, init):
    kinds = init['result']['capabilities']['codeActionProvider'][
        'codeActionKinds'
    ]
    assert kinds == ['quickfix'], kinds
    got = await respond(client, ['s1 quickfix'])
    assert methods('s2').count(CA) == 0
    await resolve(client, got['s1 quickfix'], 's1')


async def main():
    client = await LspTestEndpoint.create()
    init = await client.initialize()
    await open_doc(client)
    await (single if MODE == 'single' else full)(client, init)
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
