#!/usr/bin/env python
"""Against real pyrefly and ruff: formatting, organize-imports and
fix-all come from ruff (pyrefly offers source.fixAll too), rename from
pyrefly.  $PROJECT is an empty directory."""

import asyncio
import os
from pathlib import Path

from rassumfrassum.test2 import LspTestEndpoint

PROJECT = Path(os.environ['PROJECT'])
TEXT = 'import sys\nimport os\n\n\ndef greet(  name ):\n    return os.sep+name+sys.platform\n\n\ngreet("x")\n'
DOC = PROJECT / 'a.py'
URI = DOC.as_uri()


async def ask(client, method, params):
    req_id = await client.request(method, params)
    resp = await asyncio.wait_for(client.read_response(req_id), 30)
    assert 'error' not in resp, resp
    return resp['result']


def pos(line, character):
    return {'line': line, 'character': character}


async def main():
    DOC.write_text(TEXT, encoding='utf-8')
    client = await LspTestEndpoint.create()
    caps = {
        'workspace': {'applyEdit': True},
        'textDocument': {
            'codeAction': {
                'codeActionLiteralSupport': {
                    'codeActionKind': {
                        'valueSet': ['quickfix', 'refactor', 'source']
                    }
                }
            },
            'rename': {'prepareSupport': True},
        },
    }
    init = await client.initialize(capabilities=caps, rootUri=PROJECT.as_uri())
    assert init['result']['capabilities']['codeActionProvider'], init
    doc = {'uri': URI, 'languageId': 'python', 'version': 1, 'text': TEXT}
    await client.notify('textDocument/didOpen', {'textDocument': doc})
    await asyncio.sleep(1)  # let pyrefly index the file

    fmt = {
        'textDocument': {'uri': URI},
        'options': {'tabSize': 4, 'insertSpaces': True},
    }
    edits = await ask(client, 'textDocument/formatting', fmt)
    assert edits, edits
    assert 'def greet(name):' in edits[0]['newText'], edits

    rng = {'start': pos(0, 0), 'end': pos(0, 0)}
    ctx = {'diagnostics': [], 'only': ['source.organizeImports']}
    actions = await ask(
        client,
        'textDocument/codeAction',
        {'textDocument': {'uri': URI}, 'range': rng, 'context': ctx},
    )
    assert actions, actions
    for a in actions:
        assert a.get('kind', '').startswith('source.organizeImports'), a
        assert 'ruff' in a['title'].lower(), a

    # Both advertise source.fixAll; the route keeps it to ruff's
    ctx = {'diagnostics': [], 'only': ['source.fixAll']}
    actions = await ask(
        client,
        'textDocument/codeAction',
        {'textDocument': {'uri': URI}, 'range': rng, 'context': ctx},
    )
    for a in actions:
        assert a.get('kind', '').startswith('source.fixAll'), a
        assert 'ruff' in a['title'].lower(), a

    got = await ask(
        client,
        'textDocument/rename',
        {
            'textDocument': {'uri': URI},
            'position': pos(4, 5),
            'newName': 'hello',
        },
    )
    assert got, got
    await client.byebye()


if __name__ == '__main__':
    asyncio.run(main())
