"""Shared pieces for the doc-filter scenarios: toy server entries with
selectors, recorded-message helpers and client helpers.  Import with
`sys.path.insert(0, <test>/doc-filter-routing)`."""

import asyncio
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.join(HERE, '..', 'route-named-format', 'server.py')
R0 = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 1}}
DID = (
    'textDocument/didOpen',
    'textDocument/didChange',
    'textDocument/willSave',
    'textDocument/didSave',
    'textDocument/didClose',
)


def uri(path):
    """A file: URI under /tmp/df for relative PATH."""
    return f'file:///tmp/df/{path}'


def toy(label, doc=None, *extra, caps=None, server=SERVER, sname=None):
    """A dict entry for LABEL with the doc-filters keys in DOC,
    recording to $DF_REC/LABEL.jsonl.  SNAME is its serverInfo name."""
    cmd = [sys.executable, server, '--name', sname or label]
    if server == SERVER:
        cmd += ['--caps', json.dumps(caps or {})]
    if rec := os.environ.get('DF_REC'):
        cmd += ['--record', os.path.join(rec, f'{label}.jsonl')]
    return {'name': label, 'cmd': [*cmd, *extra], **(doc or {})}


def received(label):
    """Every message LABEL received, from its --record file."""
    path = os.path.join(os.environ['DF_REC'], f'{label}.jsonl')
    if not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        lines = [json.loads(line) for line in f if line.strip()]
    return [m for m in lines if m.get('dir') == 'in' and 'method' in m]


def doc_uri(msg):
    p = msg.get('params') or {}
    td = p.get('textDocument') if isinstance(p, dict) else None
    if isinstance(td, dict):
        return td.get('uri')
    item = p.get('item') if isinstance(p, dict) else None
    return item.get('uri') if isinstance(item, dict) else None


def did(label, u=None):
    """(method, uri) of the textDocument sync notifications LABEL got,
    only those for URI U if given."""
    out = [
        (m['method'], doc_uri(m)) for m in received(label) if m['method'] in DID
    ]
    return [x for x in out if u is None or x[1] == u]


def requests(label, method):
    """URIs of the METHOD requests LABEL received."""
    return [doc_uri(m) for m in received(label) if m['method'] == method]


def check_invariant(label, skip=()):
    """SPEC-doc-filters §3: no didChange/didSave/willSave/didClose for
    a URI whose latest message to LABEL was not a didOpen."""
    opened = set()
    for method, u in did(label):
        if u in skip:
            continue
        if method == 'textDocument/didOpen':
            opened.add(u)
            continue
        assert u in opened, f'{label} got {method} for {u} without didOpen'
        if method == 'textDocument/didClose':
            opened.discard(u)


async def open_doc(client, path, lang, text='x\n', version=1):
    doc = {
        'uri': uri(path),
        'languageId': lang,
        'version': version,
        'text': text,
    }
    await client.notify('textDocument/didOpen', {'textDocument': doc})


async def notify_doc(client, method, path, **extra):
    await client.notify(method, {'textDocument': {'uri': uri(path)}, **extra})


async def change(client, path, version, text='y\n', ranged=False):
    """A didChange of PATH to VERSION: range-less, or an insert at 0:0."""
    c = {'text': text}
    if ranged:
        c['range'] = {
            'start': {'line': 0, 'character': 0},
            'end': {'line': 0, 'character': 0},
        }
    await client.notify(
        'textDocument/didChange',
        {
            'textDocument': {'uri': uri(path), 'version': version},
            'contentChanges': [c],
        },
    )


async def ask(client, method, params, *, timeout=10):
    """METHOD's result; an error fails."""
    req_id = await client.request(method, params)
    resp = await asyncio.wait_for(client.read_response(req_id), timeout)
    assert 'error' not in resp, resp
    return resp['result']


async def shutdown(client):
    """Shut rass down; every server has recorded all it got."""
    req_id = await client.request('shutdown')
    await client.read_response(req_id)


async def finish(client):
    await client.notify('exit', {})
    if sys.platform == 'win32':
        os._exit(0)
    sys.exit(0)


async def next_publish(client, u, pred=lambda p: True):
    """The next publishDiagnostics for U satisfying PRED, and the
    seconds it took.  Every URI read goes to `client.published`."""
    t0 = asyncio.get_running_loop().time()
    while True:
        p = await asyncio.wait_for(
            client.read_notification('textDocument/publishDiagnostics'), 60
        )
        client.__dict__.setdefault('published', []).append(p['uri'])
        if p['uri'] == u and pred(p):
            return p, asyncio.get_running_loop().time() - t0


def bound_s():
    """The assert bound: a third of the aggregation timer (G8)."""
    return int(os.environ['DF_AGG_MS']) / 3000
