#!/usr/bin/env python
"""Plain-assert checks of rass's per-request protocol helpers."""

from rassumfrassum.frassum import PayloadItem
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


for name, fn in list(globals().items()):
    if name.startswith('case_'):
        fn()
        print(f'protocol-helpers: {name} ok')
