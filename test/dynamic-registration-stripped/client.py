#!/usr/bin/env python
"""Servers see dynamicRegistration false everywhere except for
didChangeWatchedFiles and didChangeConfiguration; the client's own
capabilities are untouched (SPEC-core-protocol §6).

argv[1] is the directory holding the server's --record file."""

import asyncio
import sys

from rassumfrassum.test2 import LspTestEndpoint, log, read_record

DYN = {'dynamicRegistration': True}
CAPS = {
    'textDocument': {
        'formatting': dict(DYN),
        'hover': {**DYN, 'contentFormat': ['markdown']},
        'completion': {**DYN, 'completionItem': {'snippetSupport': True}},
        'codeAction': dict(DYN),
    },
    'workspace': {
        'didChangeWatchedFiles': dict(DYN),
        'didChangeConfiguration': dict(DYN),
        'symbol': dict(DYN),
        'executeCommand': dict(DYN),
    },
    'notebookDocument': {'synchronization': dict(DYN)},
}


def dyn_flags(node, path=()):
    """Every (path, dynamicRegistration value) in NODE."""
    if not isinstance(node, dict):
        return []
    out = []
    for k, v in node.items():
        if k == 'dynamicRegistration':
            out.append(('.'.join(path), v))
        else:
            out += dyn_flags(v, (*path, k))
    return out


async def main():
    rec_dir = sys.argv[1]
    client = await LspTestEndpoint.create()
    await client.initialize(capabilities=CAPS)
    req = await client.request('shutdown')
    await asyncio.wait_for(client.read_response(req), 30)

    init = next(
        r
        for r in read_record(f'{rec_dir}/s1.rec')
        if r.get('dir') == 'in' and r.get('method') == 'initialize'
    )
    flags = dict(dyn_flags(init['params']['capabilities']))
    keep = {
        'workspace.didChangeWatchedFiles',
        'workspace.didChangeConfiguration',
    }
    assert flags, init
    for path, value in flags.items():
        assert value is (path in keep), (path, value, flags)
    assert flags['textDocument.completion'] is False, flags
    # Siblings of the flag are left alone
    hover = init['params']['capabilities']['textDocument']['hover']
    assert hover['contentFormat'] == ['markdown'], hover
    log('client', f'{len(flags)} dynamicRegistration flags as expected')
    await client.notify('exit', {})


if __name__ == '__main__':
    asyncio.run(main())
