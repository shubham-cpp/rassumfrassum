"""Pure asserts over the routing model (SPEC-response-aggregation, R13)."""

import copy

from rassumfrassum.strategy import (
    METHODS,
    NO_ROUTES,
    MethodSpec,
    Strategy,
    empty_for,
    method_spec,
)

# CONVENTIONS EMPTY row
LIST_EMPTY = {
    'textDocument/codeAction',
    'textDocument/references',
    'textDocument/inlayHint',
    'workspace/symbol',
}
for m, spec in METHODS.items():
    if m in LIST_EMPTY:
        want = []
    elif m == 'textDocument/completion':
        want = {'isIncomplete': False, 'items': []}
    elif m == 'textDocument/diagnostic':
        want = {'kind': 'full', 'items': []}
    else:
        want = None
    assert spec.empty == want, (m, spec.empty)
for m in LIST_EMPTY | {'textDocument/completion', 'textDocument/diagnostic'}:
    assert m in METHODS, m

# Unknown methods: ONE, no cap, no merge (class fan-outs use generic)
unk = method_spec('x/unknown')
assert unk == MethodSpec(Strategy.ONE), unk
assert unk.cap is None and unk.merge is None

# Every ONE/FIRST/PAIR row merges with 'first' (R7)
for m, spec in METHODS.items():
    if spec.strategy in (Strategy.ONE, Strategy.FIRST, Strategy.PAIR):
        assert spec.merge == 'first', m

# EMPTY is handed out as distinct copies (C-23)
a = empty_for('textDocument/completion')
b = empty_for('textDocument/completion')
assert a == b and a is not b
a['items'].append(1)
assert METHODS['textDocument/completion'].empty['items'] == []

# Single-target families never fan out
SINGLE = {
    'rename',
    'format',
    'format-on-type',
    'semantic-tokens',
    'will-save',
    'call-hierarchy',
    'type-hierarchy',
}
for m, spec in METHODS.items():
    assert spec.single == (spec.family in SINGLE), m

# NO_ROUTES routes nothing and keeps everything
assert NO_ROUTES.word('textDocument/hover', {}) is None
assert NO_ROUTES.keeps('textDocument/codeAction', None, {})
assert NO_ROUTES.keeps_kind(None, 'quickfix')

assert copy.deepcopy(METHODS) == METHODS
print('merge-unit: ok')
