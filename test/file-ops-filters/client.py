#!/usr/bin/env python
"""workspace/will{Create,Rename,Delete}Files reach only the servers
whose fileOperations filters match a file of the request: scheme,
glob (ignoreCase), and matches file/folder.  The record check in
run.sh asserts who got which request."""

import asyncio
import os
import sys

from test2 import LspTestEndpoint, log

D = sys.argv[1]  # holds a directory 'src' and a file 'lib'


def uri(name, scheme='file'):
    return f'{scheme}://{D}/{name}' if scheme == 'file' else f'{scheme}:{name}'


CASES = [
    # (tag, method, files): the tag rides in the first file's name
    ('py', 'workspace/willRenameFiles', [('a.py', 'b.py')]),
    ('ts', 'workspace/willRenameFiles', [('A.TS', 'B.TS')]),
    ('both', 'workspace/willRenameFiles', [('c.py', 'd.py'), ('e.ts', 'f.ts')]),
    ('none', 'workspace/willRenameFiles', [('g.txt', 'h.txt')]),
    ('untitled', 'workspace/willCreateFiles', ['untitled']),
    ('folder', 'workspace/willDeleteFiles', ['src']),
    ('file', 'workspace/willDeleteFiles', ['lib']),
]


def params(files):
    out = []
    for f in files:
        if isinstance(f, tuple):
            out.append({'oldUri': uri(f[0]), 'newUri': uri(f[1])})
        elif f == 'untitled':
            out.append({'uri': uri('x.py', 'untitled')})
        else:
            out.append({'uri': uri(f)})
    return {'files': out}


async def main():
    assert os.path.isdir(f'{D}/src') and os.path.isfile(f'{D}/lib')
    client = await LspTestEndpoint.create()
    await client.initialize()
    for tag, method, files in CASES:
        req = await client.request(method, params(files))
        resp = await asyncio.wait_for(client.read_response(req), 30)
        assert 'error' not in resp, (tag, resp)
        if tag in ('none', 'untitled'):  # nobody matched: EMPTY
            assert resp.get('result') is None, (tag, resp)
        log('client', f'{tag}: {resp.get("result")}')
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
