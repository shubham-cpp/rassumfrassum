#!/usr/bin/env python
"""Plain-assert checks of rass's per-request protocol helpers."""

from rassumfrassum.frassum import PayloadItem
from rassumfrassum.protocol import (
    cancel_stragglers,
    client_message_kind,
    ns,
    pick_error,
    watch_mask,
)
from rassumfrassum.rassum import open_request, outstanding_text, record_reply
from rassumfrassum.util import glob_matches, lsp_glob


class Proc:
    """A stand-in for an InferiorProcess (hashed by identity)."""

    def __init__(self, name):
        self.name = name


def proc(name):
    return Proc(name)


def case_outstanding_is_targets():
    s1, s2 = proc('s1'), proc('s2')
    one = open_request(1, 'textDocument/hover', [s1])
    two = open_request(2, 'textDocument/definition', [s1, s2])
    assert one.outstanding == {s1} and two.outstanding == {s1, s2}
    assert outstanding_text(two) == 'inflight id=2 outstanding=[s1, s2]'

    item = PayloadItem([], None, False)  # type: ignore[arg-type]
    record_reply(two, s2, item)
    assert two.outstanding == {s1}, two.outstanding
    assert two.aggregate == {id(s2): item}
    assert outstanding_text(two) == 'inflight id=2 outstanding=[s1]'
    record_reply(one, s1, item)
    assert not one.outstanding


def case_cancel_stragglers():
    s1, s2, s3 = proc('s1'), proc('s2'), proc('s3')
    ag = open_request(7, 'textDocument/definition', [s1, s2, s3])
    record_reply(ag, s2, PayloadItem([], None, False))  # type: ignore[arg-type]
    sent = []
    got = cancel_stragglers(ag, lambda p, m: sent.append((p, m)))
    assert {p for p, _ in sent} == {s1, s3} == set(got), sent
    for _, m in sent:
        assert m == {
            'jsonrpc': '2.0',
            'method': '$/cancelRequest',
            'params': {'id': 7},
        }, m
    # Each server gets its own message object
    assert sent[0][1] is not sent[1][1]
    # Nothing outstanding: nothing sent
    done = open_request(8, 'textDocument/hover', [])
    assert cancel_stragglers(done, lambda p, m: sent.append(m)) == []


class Srv:
    def __init__(self, label):
        self.label = label


def err(label, code, message='m', **extra):
    return PayloadItem(
        {'code': code, 'message': message, **extra}, Srv(label), True
    )  # type: ignore[arg-type]


def ok(label, payload):
    return PayloadItem(payload, Srv(label), False)  # type: ignore[arg-type]


def case_pick_error():
    order = ['s1', 's2', 's3']
    # (a) all errored: ContentModified beats ServerCancelled beats the rest
    cm, sc, rf = (
        err('s3', -32801),
        err('s2', -32802, data={'retriggerRequest': True}),
        err('s1', -32803),
    )
    got, dropped = pick_error([rf, sc, cm], order)
    assert got == cm.payload and {id(d) for d in dropped} == {id(rf), id(sc)}, (
        got,
        dropped,
    )
    got, dropped = pick_error([rf, sc], order)
    assert got == {
        'code': -32802,
        'message': 'm',
        'data': {'retriggerRequest': True},
    }, got
    assert dropped == [rf]
    # ... else the first in launch order (not arrival), message prefixed
    late, early = err('s2', -32803, 'late'), err('s1', -32603, 'early')
    got, dropped = pick_error([late, early], order)
    assert got == {'code': -32603, 'message': '[s1] early'}, got
    assert dropped == [late] and early.payload['message'] == 'early'
    # Two ContentModified: the first in launch order
    cm1, cm2 = err('s1', -32801, 'a'), err('s2', -32801, 'b')
    assert pick_error([cm2, cm1], order)[0] is cm1.payload
    # (b) some succeeded: the success wins, errors are dropped
    got, dropped = pick_error([ok('s1', [{'x': 1}]), cm], order)
    assert got is None and dropped == [cm], (got, dropped)
    got, dropped = pick_error([ok('s1', None), rf], order)
    assert got is None and dropped == [rf]
    # ... unless every success is empty and one error is ContentModified
    for empty in (None, [], {}):
        got, dropped = pick_error(
            [ok('s1', empty), ok('s2', []), cm, rf], order
        )
        assert got is cm.payload and dropped == [rf], (empty, got, dropped)
    # No errors at all
    assert pick_error([ok('s1', []), ok('s2', [1])], order) == (None, [])
    # (d) a single reply is verbatim (no prefix)
    assert pick_error([rf], order) == (rf.payload, [])
    assert rf.payload['message'] == 'm'


def case_ns():
    assert ns(0, 1) == '0:1'
    assert ns(1, 1) == '1:1' != ns(0, 1)
    assert ns(2, 'tok') == '2:tok'
    # An int and a str original stay distinct after namespacing
    # only through the owner's dict; the strings themselves collide
    assert ns(0, 1) == ns(0, '1')
    assert isinstance(ns(3, 7), str)


def case_client_message_kind():
    k = client_message_kind
    assert k([1]) == k(None) == k('x') == 'invalid'
    assert k({'jsonrpc': '2.0'}) == 'invalid'
    assert k({'id': 1}) == 'invalid'  # neither method nor result/error
    assert k({'id': [1], 'method': 'm'}) == 'invalid'
    assert k({'id': True, 'method': 'm'}) == 'invalid'
    assert k({'id': None, 'method': 'm'}) == 'invalid'
    assert k({'id': 1, 'method': 2}) == 'invalid'
    assert k({'method': 'm'}) == 'notification'
    assert (
        k({'id': 1, 'method': 'm'})
        == k({'id': 'a', 'method': 'm'})
        == 'request'
    )
    assert (
        k({'id': 1, 'result': None})
        == k({'id': 'a', 'error': {}})
        == 'response'
    )
    assert k({'id': False, 'result': 1}) == 'invalid'
    assert k({'id': None, 'error': {}}) == k({'result': 1}) == 'null-response'


def case_lsp_glob():
    def m(pat, path):
        return lsp_glob(pat).fullmatch(path) is not None

    assert m('**/*.py', 'a.py') and m('**/*.py', 'x/y/a.py')
    assert not m('**/*.py', 'a.pyc')
    assert m('src/**/*.ts', 'src/a/b/c.ts') and m('src/**/*.ts', 'src/c.ts')
    assert not m('src/**/*.ts', 'lib/src/c.ts')
    assert m('*.{js,ts}', 'a.js') and m('*.{js,ts}', 'a.ts')
    assert not m('*.{js,ts}', 'a.py')
    assert m('*.{j{s,sx},ts}', 'a.jsx')  # nested
    assert m('[!a]b', 'cb') and not m('[!a]b', 'ab')
    assert m('[a-c]x', 'bx') and not m('[a-c]x', 'dx')
    assert m('*', 'abc') and not m('*', 'a/b')  # '*' does not cross '/'
    assert m('a?c', 'abc') and not m('a?c', 'a/c')
    assert m('a.b', 'a.b') and not m('a.b', 'axb')  # escaped
    assert m('a/**', 'a/x/y') and m('**', 'x/y')
    assert m('a{b', 'a{b') and m('a[b', 'a[b')  # unclosed: literal
    assert not m('[!a]', '/')  # a class never matches '/'
    assert lsp_glob('*.py') is lsp_glob('*.py')  # cached


def case_glob_matches():
    g = glob_matches
    assert g('*.py', '/w/a/b.py')  # implicit **/
    assert g('src/**/*.py', '/w/src/a/c.py')
    assert not g('src/**/*.py', '/w/lib/a/c.py')
    assert g('**/*.py', '/a.py')
    assert not g('/w/*.py', '/w/a/b.py')  # leading '/' anchors at root
    assert g('/w/*.py', '/w/b.py')
    assert g('*.py', '/w/a.py', base='/w')
    assert g('*.py', '/w/a.py', base='/w/')
    assert not g('*.py', '/x/a.py', base='/w')
    assert not g('*.py', '/wx/a.py', base='/w')  # not a path prefix
    assert not g('*.py', '/w/a/b.py', base='/w')  # relative: no implicit **/
    assert g('**/*.py', '/w/a/b.py', base='/w')


def case_watch_mask():
    assert [watch_mask(t) for t in (1, 2, 3)] == [1, 2, 4]
    assert watch_mask(0) == watch_mask(4) == watch_mask(None) == 0
    assert watch_mask(True) == watch_mask('1') == 0


for name, fn in list(globals().items()):
    if name.startswith('case_'):
        fn()
        print(f'protocol-helpers: {name} ok')
