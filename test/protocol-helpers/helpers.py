#!/usr/bin/env python
"""Plain-assert checks of rass's per-request protocol helpers."""

from rassumfrassum.frassum import PayloadItem
from rassumfrassum.protocol import cancel_stragglers
from rassumfrassum.rassum import open_request, outstanding_text, record_reply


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


for name, fn in list(globals().items()):
    if name.startswith('case_'):
        fn()
        print(f'protocol-helpers: {name} ok')
