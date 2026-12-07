"""Pure asserts over the routing model (SPEC-response-aggregation, R13)."""

import asyncio
import copy
from types import SimpleNamespace

import rassumfrassum.frassum as _frassum
from rassumfrassum.frassum import (
    DirectResponse,
    LspLogic,
    PayloadItem,
    RouteTargetDead,
    Server,
)
from rassumfrassum.merge import (
    CAP_MERGES,
    MERGES,
    NORMALISERS,
    MergeCtx,
    clean_cap,
    is_empty,
)
from rassumfrassum.serverspec import ServerSpec
from rassumfrassum.stash import MISSING, DiagIndex, ResolveStash, fingerprint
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
    'textDocument/documentColor',
    'textDocument/colorPresentation',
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


# The pipeline over fake servers (SPEC-RA §1, §2)
async def _noop(*_args):
    return None


def srv(label, **caps):
    return Server(spec=ServerSpec(label=label, cmd=(label,)), caps=caps)


def make_logic(servers, cls=LspLogic):
    opts = SimpleNamespace(stream_diagnostics=False, drop_tardy=True)
    return cls(servers, _noop, _noop, _noop, _noop, opts)


class FakeRoutes:
    def __init__(self, words):
        self.words = words

    def word(self, method, params):
        return self.words.get(method)

    def keeps(self, method, server, item):
        return True

    def keeps_kind(self, server, kind):
        return True


s1, s2, s3 = srv('s1'), srv('s2'), srv('s3')
logic = make_logic([s1, s2, s3])
assert LspLogic.intercepts == frozenset() and logic.intercepts == frozenset()
assert logic.routes is NO_ROUTES and logic.merge_hover is True

FIRST_SPEC = MethodSpec(Strategy.FIRST, 'document-highlight', merge='first')
SINGLE_SPEC = MethodSpec(Strategy.ONE, 'rename', single=True, merge='first')
cands = [s1, s2, s3]


def words(w, spec=FIRST_SPEC, cs=cands, lg=logic):
    lg.routes = FakeRoutes({'m': w})
    try:
        return lg.select_targets('m', spec, cs, {})
    finally:
        lg.routes = NO_ROUTES


assert words('primary') == [s1]
assert words('primary', cs=[s2, s3]) == [s2]  # primary not a candidate
assert words('first') == cands
assert words('all') == cands  # `all` on a FIRST family: every candidate
assert words('none') == []
assert words(('s3', 's1')) == [s1, s3]  # rank order, not list order
assert words(('s3', 's1'), spec=SINGLE_SPEC) == [s1]
assert words('all', spec=SINGLE_SPEC) == [s1]
assert words(('s2',), cs=[s1, s3]) == []  # live but not a candidate
# No route word: the default strategy
assert logic.select_targets('m', FIRST_SPEC, cands, {}) == cands
assert logic.select_targets('m', SINGLE_SPEC, cands, {}) == [s1]

# A LABEL route to a dead server: RouteTargetDead, then -32803
s2.dead = True
try:
    words(('s2',), cs=[s1, s3])
    raise AssertionError('no RouteTargetDead')
except RouteTargetDead as e:
    assert e.label == 's2'
assert words(('s2', 's3'), cs=[s1, s3]) == [s3]  # a live one is left
# primary never raises, even with the primary dead
assert words('primary', cs=[s3]) == [s3]


class LiveOnly(LspLogic):
    """crash-isolation's liveness clause, ahead of time."""

    def admits(self, server, method, params):
        return not server.dead


dlogic = make_logic(cands, LiveOnly)
dlogic.routes = FakeRoutes({'textDocument/hover': ('s2',)})
out = asyncio.run(dlogic.on_client_request('textDocument/hover', {}, cands))
assert isinstance(out, DirectResponse) and out.is_error, out
assert out.payload['code'] == -32803 and 's2' in out.payload['message']
s2.dead = False

# Sticky owner not a candidate: no target, never another server
STICKY = MethodSpec(
    Strategy.ONE,
    'semantic-tokens',
    single=True,
    merge='first',
    owner_key='semanticTokens',
)
logic.owners['semanticTokens'] = s2
assert logic.select_targets('m', STICKY, cands, {}) == [s2]
assert logic.select_targets('m', STICKY, [s1, s3], {}) == []
del logic.owners['semanticTokens']
assert logic.select_targets('m', STICKY, cands, {}) == []


# PAIR: the target is computed with this request's params (C-8)
class RefusesS1ForB(LspLogic):
    def admits(self, server, method, params):
        doc = (params or {}).get('textDocument', {})
        return not (server.label == 'p1' and doc.get('uri') == 'file:///b.py')


p1 = srv('p1', renameProvider={'prepareProvider': True})
p2 = srv('p2', renameProvider={'prepareProvider': True})
p3 = srv('p3', renameProvider=True)
plogic = make_logic([p1, p2, p3], RefusesS1ForB)
PAIR = MethodSpec(
    Strategy.PAIR,
    'rename',
    single=True,
    merge='first',
    pair='textDocument/rename',
    sub=('prepareProvider',),
)
a_py = {'textDocument': {'uri': 'file:///a.py'}}
b_py = {'textDocument': {'uri': 'file:///b.py'}}
pc = plogic.candidates('textDocument/prepareRename', PAIR, b_py)
assert plogic.select_targets('m', PAIR, pc, a_py) == [p1]
assert plogic.select_targets('m', PAIR, pc, b_py) == [p2]
nolog = make_logic([p3, p1])
assert nolog.select_targets('m', PAIR, [p3, p1], a_py) == []  # p3: no sub

# merge_hover False: hover/signature-help use primary; a route wins
HOVER = MethodSpec(Strategy.MERGE, 'hover', merge='hover')
SIG = MethodSpec(Strategy.FIRST, 'signature-help', merge='first')
logic.merge_hover = False
assert logic.select_targets('m', HOVER, cands, {}) == [s1]
assert logic.select_targets('m', SIG, cands, {}) == [s1]
assert logic.select_targets('m', FIRST_SPEC, cands, {}) == cands
assert words('all', spec=HOVER) == cands
logic.merge_hover = True
assert logic.select_targets('m', HOVER, cands, {}) == cands

# ready(): FIRST dispatches on a non-empty answer no outstanding
# server outranks (SPEC-RA §10); empties and errors never do
SH, DH = 'textDocument/signatureHelp', 'textDocument/documentHighlight'
sig_ok = {'signatures': [{'label': 'f'}]}
assert logic.ready(SH, [PayloadItem(sig_ok, s1, False)], [s2, s3]) is True
assert logic.ready(SH, [PayloadItem(sig_ok, s2, False)], [s1, s3]) is False
assert logic.ready(SH, [PayloadItem(sig_ok, s2, False)], [s3]) is True
assert (
    logic.ready(SH, [PayloadItem({'signatures': []}, s1, False)], [s2]) is False
)
assert logic.ready(DH, [PayloadItem({}, s1, False)], [s2]) is False
err = {'code': -32603, 'message': 'x'}
assert logic.ready(DH, [PayloadItem(err, s1, True)], [s2]) is False
assert (
    logic.ready('textDocument/definition', [PayloadItem([1], s1, False)], [s2])
    is False
)

# HOVER_POLICY: grace once the top-ranked target answered non-empty
HV = 'textDocument/hover'
hv_ok = {'contents': 'x'}
assert logic.ready(HV, [PayloadItem(hv_ok, s1, False)], [s2]) == 0.15
assert logic.ready(HV, [PayloadItem(hv_ok, s2, False)], [s1]) is False
assert (
    logic.ready(HV, [PayloadItem({'contents': ''}, s1, False)], [s2]) is False
)
assert logic.ready(HV, [PayloadItem(err, s1, True)], [s2]) is False
two = [PayloadItem(None, s1, False), PayloadItem(hv_ok, s2, False)]
assert logic.ready(HV, two, [s3]) is False  # s1 empty: no grace

# signatureHelp trigger prefilter: trigger or retrigger characters;
# nobody's character, or none at all, keeps every target
t1 = srv('t1', signatureHelpProvider={'triggerCharacters': ['(']})
t2 = srv('t2', signatureHelpProvider={'retriggerCharacters': [',']})
t3 = srv('t3', signatureHelpProvider=True)
tl = make_logic([t1, t2, t3])
sh_spec = tl.method_spec(SH)
assert sh_spec.prefilter == 'signature-trigger'


def trig(ch):
    ctx = (
        {'triggerKind': 2, 'triggerCharacter': ch} if ch else {'triggerKind': 1}
    )
    return tl.select_targets(SH, sh_spec, [t1, t2, t3], {'context': ctx})


assert trig('(') == [t1] and trig(',') == [t2]
assert trig('#') == [t1, t2, t3] and trig(None) == [t1, t2, t3]

# choose_server = select_targets(...)[:1] over the candidates
c1, c2 = srv('c1'), srv('c2', renameProvider=True)
clogic = make_logic([c1, c2])
assert clogic.choose_server('textDocument/rename') == [c2]
assert clogic.choose_server('textDocument/hover') == []  # no hoverProvider


# Merges (RA-3): total over a shape matrix, rank order
class It:
    def __init__(self, payload, server=None):
        self.payload = payload
        self.server = server or s1


SHAPES = [
    None,
    {},
    [],
    '',
    '  ',
    0,
    1.5,
    True,
    'text',
    [1, 'x', None],
    {'a': 1},
    {'items': 'garbage'},
    {'items': [1, None, {'x': 1}]},
    {'contents': None},
    {'signatures': None},
    [[[]]],
    {'contents': [{}]},
]
for fn in MERGES.values():
    for m in ('textDocument/hover', 'x/unknown', 'textDocument/completion'):
        ctx = MergeCtx(m, method_spec(m))
        for a in SHAPES:
            for b in SHAPES:
                fn([It(copy.deepcopy(a)), It(copy.deepcopy(b), s2)], ctx)
        fn([], ctx)

ctx = MergeCtx('x/list', method_spec('x/list'))
gen = MERGES['generic']
assert gen([It([1, {'a': 1}]), It([{'a': 1}, 2])], ctx) == [1, {'a': 1}, 2]
assert gen([It({'a': 1, 'l': [1]}), It({'a': 2, 'b': 3, 'l': [2]})], ctx) == {
    'a': 1,
    'b': 3,
    'l': [1, 2],
}
assert gen([It(None), It('x'), It([1])], ctx) == 'x'  # mixed: first non-empty
assert gen([It([]), It(None)], ctx) is None  # all empty: EMPTY
first = MERGES['first']
assert first([It(None), It({'contents': ' '}), It([1], s2)], ctx) == [1]
# per_pos (RA-16): index i is the first non-null by rank; the result
# has one entry per position, a short array counts as null
SR = 'textDocument/selectionRange'
SRSPEC = method_spec(SR)
assert SRSPEC.strategy is Strategy.PER_POS and SRSPEC.merge == 'per_pos'
assert SRSPEC.cap == 'selectionRangeProvider'
assert (
    CAP_MERGES['selectionRangeProvider'] is CAP_MERGES['hoverProvider']
)  # any-of
pp = MERGES['per_pos']
two_pos = {'positions': [{'line': 0, 'character': 0}] * 2}
sctx = MergeCtx(SR, SRSPEC, params=two_pos)
assert pp([It(['r', None]), It(['x', 'y'], s2)], sctx) == ['r', 'y']
assert pp([It(['r']), It(['x'], s2)], sctx) == ['r', None]
assert pp([It(None), It(['x'], s2)], sctx) == ['x', None]
assert pp([It([None, None]), It(None, s2)], sctx) is None
assert pp([It([]), It([None], s2)], sctx) is None
three = MergeCtx(SR, SRSPEC, params={'positions': [1, 2, 3]})
assert pp([It(['r']), It([None, 'y'], s2)], three) == ['r', 'y', None]
# Without positions: the longest answer's length
assert pp([It(['r']), It([None, 'y'], s2)], MergeCtx(SR, SRSPEC)) == ['r', 'y']

# process_responses hands the request's params to the merge
got = logic.process_responses(
    SR,
    [PayloadItem(['r'], s1, False), PayloadItem([None, 'y'], s2, False)],
    {'positions': [1, 2, 3]},
)
assert got == (['r', 'y', None], False), got

# locations / references (RA-18): (uri, range) dedup, Location[]
# unless the client takes links ([emacs] up-conversion, RA-30)
DEF, REF = 'textDocument/definition', 'textDocument/references'
RG = {'start': {'line': 1, 'character': 0}, 'end': {'line': 1, 'character': 3}}
WIDE = {
    'start': {'line': 0, 'character': 0},
    'end': {'line': 4, 'character': 0},
}
LA = {'uri': 'file:///a', 'range': RG}
LB = {'uri': 'file:///b', 'range': RG}
KA = {'targetUri': 'file:///a', 'targetRange': WIDE, 'targetSelectionRange': RG}
KB = {'targetUri': 'file:///b', 'targetRange': WIDE, 'targetSelectionRange': RG}
links_ok = {'textDocument': {'definition': {'linkSupport': True}}}
dctx = MergeCtx(DEF, method_spec(DEF))
lctx = MergeCtx(DEF, method_spec(DEF), links_ok)
rctx = MergeCtx(
    REF,
    method_spec(REF),
    {'textDocument': {'references': {'linkSupport': True}}},
)
loc = MERGES['locations']
assert MERGES['references'] is loc
assert loc([It([KA]), It(LB, s2)], dctx) == [LA, LB]
assert loc([It([LA]), It([KA], s2)], dctx) == [LA]
assert loc([It([KA, 'junk', {'uri': 1}]), It([KB], s2)], lctx) == [KA, KB]
LKB = {'targetUri': 'file:///b', 'targetRange': RG, 'targetSelectionRange': RG}
assert loc([It([KA]), It([LB], s2)], lctx) == [KA, LKB]  # [emacs] up-converted
assert NORMALISERS["locations"](LB, lctx) == [LKB]
assert loc([It([KA]), It([KB], s2)], rctx) == [LA, LB]  # references: always
assert loc([It(None), It(['junk'], s2)], dctx) is None
junk = [
    {'uri': 1, 'range': RG},
    {'uri': 'u', 'range': 'r'},
    {'targetUri': 1, 'targetRange': RG},
]
assert loc([It(junk), It(junk, s2)], dctx) is None
assert loc([It([{'targetUri': 'file:///a', 'targetRange': RG}])], dctx) == [LA]
norm = NORMALISERS['locations']
assert (
    norm(KA, dctx) == [LA]
    and norm([KA], lctx) == [KA]
    and norm(None, dctx) is None
)
assert NORMALISERS['references'] is norm
# process_responses normalises a single responder too (§6 step 3)
got = logic.process_responses(DEF, [PayloadItem([KA, 7], s1, False)], {})
assert got == ([LA], False), got

# completion (RA-21): one CompletionList, isIncomplete OR, no dedup
CO = 'textDocument/completion'
COSPEC = method_spec(CO)
cs1 = srv('c1', completionProvider={'allCommitCharacters': ['.']})
cs2 = srv('c2', completionProvider={'allCommitCharacters': [';']})
cs3 = srv('c3', completionProvider=True)
cc_ok = {
    'textDocument': {
        'completion': {'completionItem': {'commitCharactersSupport': True}}
    }
}
cctx = MergeCtx(CO, COSPEC, cc_ok, responders=3, servers=[cs1, cs2, cs3])
com = MERGES['completion']
got = com(
    [
        It([{'label': 'a'}], cs1),
        It(
            {
                'isIncomplete': True,
                'items': [
                    {'label': 'a'},
                    {'label': 'b', 'commitCharacters': []},
                ],
            },
            cs2,
        ),
        It({'isIncomplete': False, 'items': [{'label': 'c'}]}, cs3),
    ],
    cctx,
)
# The owner's (c1) items get nothing; c2's lacking ones get c2's
assert got == {
    'isIncomplete': True,
    'items': [
        {'label': 'a'},
        {'label': 'a', 'commitCharacters': [';']},
        {'label': 'b', 'commitCharacters': []},
        {'label': 'c'},
    ],
}, got
# Without commitCharactersSupport nothing is copied
plain_cc = MergeCtx(CO, COSPEC, {}, responders=2, servers=[cs1, cs2])
got = com([It([{'label': 'a'}], cs1), It([{'label': 'b'}], cs2)], plain_cc)
assert got == {
    'isIncomplete': False,
    'items': [{'label': 'a'}, {'label': 'b'}],
}, got
assert com([It(None, cs1), It('junk', cs2)], plain_cc) == method_spec(CO).empty

# itemDefaults materialisation table (SPEC-RA §6.1)
ER = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 1}}
IR = {'insert': ER, 'replace': ER}


def mat(defaults, item, apply=None, ctx=cctx):
    lst = {'items': [item], 'itemDefaults': defaults}
    if apply is not None:
        lst['applyKind'] = apply
    out = NORMALISERS['completion'](lst, ctx)
    return out['items'][0], out


MAT = [
    (
        {'commitCharacters': ['(']},
        {'label': 'x'},
        None,
        {'label': 'x', 'commitCharacters': ['(']},
    ),
    (
        {'commitCharacters': ['(']},
        {'label': 'x', 'commitCharacters': [')']},
        None,
        {'label': 'x', 'commitCharacters': [')']},
    ),
    (
        {'commitCharacters': ['(']},
        {'label': 'x', 'commitCharacters': [')']},
        {'commitCharacters': 1},
        {'label': 'x', 'commitCharacters': [')']},
    ),
    (
        {'commitCharacters': ['(']},
        {'label': 'x', 'commitCharacters': [')', '(']},
        {'commitCharacters': 2},
        {'label': 'x', 'commitCharacters': ['(', ')']},
    ),
    (
        {'insertTextFormat': 2, 'insertTextMode': 1},
        {'label': 'x', 'insertTextFormat': 1},
        None,
        {'label': 'x', 'insertTextFormat': 1, 'insertTextMode': 1},
    ),
    (
        {'data': {'a': 1}},
        {'label': 'x'},
        None,
        {'label': 'x', 'data': {'a': 1}},
    ),
    (
        {'data': {'a': 1}},
        {'label': 'x', 'data': {'b': 2}},
        None,
        {'label': 'x', 'data': {'b': 2}},
    ),
    (
        {'data': {'a': 1, 'b': 0}},
        {'label': 'x', 'data': {'b': 2}},
        {'data': 2},
        {'label': 'x', 'data': {'a': 1, 'b': 2}},
    ),
    (
        {'data': 5},
        {'label': 'x', 'data': {'b': 2}},
        {'data': 2},
        {'label': 'x', 'data': {'b': 2}},
    ),
    (
        {'editRange': ER},
        {'label': 'x'},
        None,
        {'label': 'x', 'textEdit': {'range': ER, 'newText': 'x'}},
    ),
    (
        {'editRange': ER},
        {'label': 'x', 'textEditText': 'y'},
        None,
        {'label': 'x', 'textEdit': {'range': ER, 'newText': 'y'}},
    ),
    (
        {'editRange': IR},
        {'label': 'x'},
        None,
        {
            'label': 'x',
            'textEdit': {'newText': 'x', 'insert': ER, 'replace': ER},
        },
    ),
    (
        {'editRange': ER},
        {'label': 'x', 'textEdit': {'range': RG, 'newText': 'z'}},
        None,
        {'label': 'x', 'textEdit': {'range': RG, 'newText': 'z'}},
    ),
    ('junk', {'label': 'x'}, 'junk', {'label': 'x'}),
]
for defaults, item, apply, want in MAT:
    got, lst = mat(copy.deepcopy(defaults), copy.deepcopy(item), apply)
    assert got == want, (defaults, item, apply, got)
    assert 'itemDefaults' not in lst and 'applyKind' not in lst, lst
# A half InsertReplaceEdit is not one
half = {'insert': ER, 'start': ER['start'], 'end': ER['end']}
got, _ = mat({'editRange': half}, {'label': 'x'})
assert got == {'label': 'x', 'textEdit': {'range': half, 'newText': 'x'}}, got
# An empty but incomplete answer still says so
got = com([It({'isIncomplete': True, 'items': []}, cs1)], plain_cc)
assert got == {'isIncomplete': True, 'items': []}, got
# Defaults are copied, not shared between items
two = {
    'items': [{'label': 'p'}, {'label': 'q'}],
    'itemDefaults': {'data': {'k': []}},
}
two = NORMALISERS['completion'](two, cctx)
assert two['items'][0]['data'] is not two['items'][1]['data']
two = {
    'items': [{'label': 'p'}, {'label': 'q'}],
    'itemDefaults': {'commitCharacters': ['(']},
}
two = NORMALISERS['completion'](two, cctx)
assert (
    two['items'][0]['commitCharacters']
    is not two['items'][1]['commitCharacters']
)
# One responder and a client that takes itemDefaults: untouched
idc = {
    'textDocument': {
        'completion': {'completionList': {'itemDefaults': ['data']}}
    }
}
keep = {'items': [{'label': 'x'}], 'itemDefaults': {'data': 1}}
assert (
    NORMALISERS['completion'](copy.deepcopy(keep), MergeCtx(CO, COSPEC, idc))
    == keep
)
got, _ = mat(
    {'data': 1}, {'label': 'x'}, ctx=MergeCtx(CO, COSPEC, idc, responders=2)
)
assert got == {'label': 'x', 'data': 1}, got
got, _ = mat({'data': 1}, {'label': 'x'}, ctx=MergeCtx(CO, COSPEC, {}))
assert got == {'label': 'x', 'data': 1}, got

# hover (RA-14): blocks by rank, deduped, one MarkupContent
HSPEC = method_spec('textDocument/hover')
hov = MERGES['hover']
hctx = MergeCtx('textDocument/hover', HSPEC)
plain_client = {'textDocument': {'hover': {'contentFormat': ['plaintext']}}}
pctx = MergeCtx('textDocument/hover', HSPEC, plain_client)
R = {'start': {'line': 1, 'character': 0}, 'end': {'line': 1, 'character': 2}}
h1 = {'contents': {'kind': 'markdown', 'value': '**A**'}}
h2 = {'contents': 'B', 'range': R}
got = hov([It(h1), It(h2, s2)], hctx)
assert got == {
    'contents': {'kind': 'markdown', 'value': '**A**\n\n---\n\nB'},
    'range': R,
}, got
# Dedup to one block: the first contributor's payload, unchanged
same = {'contents': {'kind': 'markdown', 'value': ' **A** '}}
assert hov([It(h1), It(same, s2)], hctx) is h1
# Empties dropped; one left passes through
assert hov([It({}), It(None), It({'contents': ' '}), It(h2, s2)], hctx) is h2
assert hov([It(None), It({'contents': []})], hctx) is None
# MarkedString + {language, value}, and an array of them
ms = {'contents': [{'language': 'py', 'value': 'x: int'}, 'doc']}
got = hov([It(ms), It(h2, s2)], hctx)['contents']['value']
assert got == '```py\nx: int\n```\n\ndoc\n\n---\n\nB', got
# Plaintext escaped in markdown; plaintext out if the client asks
pt = {'contents': {'kind': 'plaintext', 'value': 'a*b_c'}}
got = hov([It(pt), It(h2, s2)], hctx)['contents']['value']
assert got == 'a\\*b\\_c\n\n---\n\nB', got
got = hov([It(pt), It(ms, s2)], pctx)['contents']
assert got == {'kind': 'plaintext', 'value': 'a*b_c\n\n---\n\nx: int\n\ndoc'}, (
    got
)
assert HSPEC.strategy is Strategy.MERGE and HSPEC.cap == 'hoverProvider'

hl = MergeCtx('textDocument/references', method_spec('textDocument/references'))
e1, e2 = first([It(None)], hl), first([It(None)], hl)
assert e1 == [] and e1 is not e2
cc = MERGES['concat']
assert cc([It([1]), It('junk'), It([2, 3])], hl) == [1, 2, 3]

pd = MergeCtx('textDocument/diagnostic', method_spec('textDocument/diagnostic'))
d1 = {'kind': 'full', 'resultId': 'r1', 'items': [{'message': 'a'}]}
d2 = {'kind': 'full', 'items': [{'message': 'b', 'source': 'mine'}, 7]}
res = MERGES['pull_diagnostics']([It(d1, s1), It(d2, s2)], pd)
assert res == {
    'kind': 'full',
    'items': [
        {'message': 'a', 'source': 's1'},
        {'message': 'b', 'source': 'mine'},
        7,
    ],
}, res
assert MERGES['pull_diagnostics']([], pd) == {'kind': 'full', 'items': []}

for empty in (
    None,
    [],
    {},
    '',
    ' \n',
    {'contents': ''},
    {'contents': []},
    {'contents': {'kind': 'markdown', 'value': ' '}},
    {'contents': ['', {'language': 'py', 'value': ''}]},
    {'signatures': []},
    {'isIncomplete': False, 'items': []},
    {'kind': 'full', 'items': []},
):
    assert is_empty(empty), empty
for full in (
    {'contents': 'x'},
    {'signatures': [{}]},
    [None],
    0,
    {'isIncomplete': True, 'items': []},
    {'a': 1},
):
    assert not is_empty(full), full

# workspace/symbol: deduped on name/kind/container/uri/range, rank order
loc = {'uri': 'file:///a', 'range': {'start': {'line': 1, 'character': 0}}}
sym = {'name': 'f', 'kind': 12, 'location': loc}
ws_ctx = MergeCtx('workspace/symbol', METHODS['workspace/symbol'])
ws = MERGES['workspace_symbols'](
    [
        SimpleNamespace(payload=[sym, {**sym, 'kind': 6}], server=s1),
        SimpleNamespace(payload=[dict(sym), 'junk'], server=s2),
        SimpleNamespace(payload=None, server=s3),
    ],
    ws_ctx,
)
assert ws == [sym, {**sym, 'kind': 6}, 'junk'], ws


# inlayHint: deduped on (position, label text, kind), sorted by
# position, rank order kept at one position; non-objects dropped
def hint(c, label, kind=1):
    return {
        'position': {'line': 0, 'character': c},
        'label': label,
        'kind': kind,
    }


got = MERGES['inlay'](
    [
        SimpleNamespace(payload=[hint(5, 'a'), hint(1, 'z')], server=s1),
        SimpleNamespace(
            payload=[hint(5, [{'value': 'a'}]), hint(5, 'a', 2), 'junk', {}],
            server=s2,
        ),
        SimpleNamespace(payload={'x': 1}, server=s3),
    ],
    MergeCtx('textDocument/inlayHint', METHODS['textDocument/inlayHint']),
)
assert got == [hint(1, 'z'), hint(5, 'a'), hint(5, 'a', 2), {}], got

# A merge that raises degrades to first-by-rank, never to an exception
saved = MERGES['concat']
MERGES['concat'] = lambda items, ctx: 1 / 0
try:
    got = logic.process_responses(
        'textDocument/codeAction',
        [PayloadItem([2], s2, False), PayloadItem([1], s1, False)],
    )
finally:
    MERGES['concat'] = saved
assert got == ([1], False), got

# No target: a fresh EMPTY[method] as a DirectResponse (§4, C-23)
for m, want in (
    ('textDocument/codeAction', []),
    ('textDocument/completion', {'isIncomplete': False, 'items': []}),
):
    a = asyncio.run(logic.on_client_request(m, {}, [s1, s2, s3]))
    b = asyncio.run(logic.on_client_request(m, {}, [s1, s2, s3]))
    assert isinstance(a, DirectResponse) and not a.is_error, a
    assert a.payload == want and a.payload is not b.payload, a

# All successes empty: EMPTY[method]; extension methods keep theirs
pr = logic.process_responses
got = pr(
    'textDocument/completion',
    [PayloadItem(None, s1, False), PayloadItem([], s2, False)],
)
assert got == ({'isIncomplete': False, 'items': []}, False), got
assert pr('textDocument/references', [PayloadItem(None, s1, False)]) == (
    [],
    False,
)
assert pr('x/ext', [PayloadItem({}, s1, False)]) == ({}, False)


# Capability merges, one assert per SPEC-RA §5 row (RA-7)
def cm(key, *vals, routes=NO_ROUTES):
    servers = (s1, s2, s3)
    return CAP_MERGES[key](list(zip(servers, vals)), routes)


# Principles: false+true -> true, false only -> omitted, no workDoneProgress
assert cm('hoverProvider', False, True) is True
assert cm('hoverProvider', False) is None
assert cm('referencesProvider', {'workDoneProgress': True}) is True
assert clean_cap({'workDoneProgress': True}) is True
assert clean_cap({'id': 'x', 'documentSelector': [], 'a': 1}) == {'a': 1}
assert clean_cap(False) is None and clean_cap(None) is None
# Chosen verbatim minus workDoneProgress
assert cm(
    'renameProvider',
    {'prepareProvider': True, 'workDoneProgress': True},
    {'prepareProvider': False},
) == {'prepareProvider': True}
assert cm('colorProvider', True) is True
assert cm('documentFormattingProvider') is None
# completion: triggers ordered union, resolve any, allCommitCharacters
# highest-ranked, labelDetailsSupport any
got = cm(
    'completionProvider',
    {'triggerCharacters': ['.', ':'], 'allCommitCharacters': ['(']},
    {
        'triggerCharacters': [':', '>'],
        'resolveProvider': True,
        'allCommitCharacters': [';'],
        'completionItem': {'labelDetailsSupport': True},
        'workDoneProgress': True,
    },
)
assert got == {
    'triggerCharacters': ['.', ':', '>'],
    'resolveProvider': True,
    'allCommitCharacters': ['('],
    'completionItem': {'labelDetailsSupport': True},
}, got
assert cm('completionProvider', {}, {'workDoneProgress': True}) is True
# codeAction: kinds union via keeps_kind; omitted if one target is
# true or kind-less; resolve any; documentation union
got = cm(
    'codeActionProvider',
    {'codeActionKinds': ['quickfix', 'refactor']},
    {'codeActionKinds': ['source', 'quickfix'], 'resolveProvider': True},
)
assert got == {
    'codeActionKinds': ['quickfix', 'refactor', 'source'],
    'resolveProvider': True,
}, got


class NoRefactorFromS1(FakeRoutes):
    def keeps_kind(self, server, kind):
        return not (server is s1 and kind == 'refactor')


got = cm(
    'codeActionProvider',
    {'codeActionKinds': ['quickfix', 'refactor']},
    {'codeActionKinds': ['source']},
    routes=NoRefactorFromS1({}),
)
assert got == {'codeActionKinds': ['quickfix', 'source']}, got
assert cm('codeActionProvider', {'codeActionKinds': ['a']}, True) is True
assert cm('codeActionProvider', {'codeActionKinds': ['a']}, {}) is True
doc = {'kind': 'refactor', 'command': {'title': 't', 'command': 'c'}}
assert cm(
    'codeActionProvider',
    {'documentation': [doc]},
    {'documentation': [doc]},
) == {'documentation': [doc]}
# inlayHint / workspaceSymbol: resolveProvider any
for k in ('inlayHintProvider', 'workspaceSymbolProvider'):
    assert cm(k, True, {'resolveProvider': True}) == {'resolveProvider': True}
    assert cm(k, True, {'resolveProvider': False}) is True
    assert cm(k, False) is None
# signatureHelp: ordered unions
assert cm(
    'signatureHelpProvider',
    {'triggerCharacters': ['('], 'retriggerCharacters': [',']},
    {'triggerCharacters': [',', '(']},
) == {'triggerCharacters': ['(', ','], 'retriggerCharacters': [',']}
# executeCommand: ordered dedup union
assert cm(
    'executeCommandProvider',
    {'commands': ['a', 'b'], 'workDoneProgress': True},
    {'commands': ['b', 'c']},
) == {'commands': ['a', 'b', 'c']}
# workspace: workspaceFolders any, fileOperations filters union
f1 = {'pattern': {'glob': '**/*.py'}}
f2 = {'pattern': {'glob': '**/*.ts'}}
assert cm(
    'workspace',
    {
        'workspaceFolders': {'supported': False},
        'fileOperations': {'didRename': {'filters': [f1]}},
    },
    {
        'workspaceFolders': {'supported': True, 'changeNotifications': 'id'},
        'fileOperations': {'didRename': {'filters': [f2, f1]}},
    },
) == {
    'workspaceFolders': {'supported': True, 'changeNotifications': True},
    'fileOperations': {'didRename': {'filters': [f1, f2]}},
}
# experimental: rank dmerge, primary wins
assert cm('experimental', {'a': 1}, {'a': 2, 'b': 3}) == {'a': 1, 'b': 3}
assert cm('positionEncoding', 'utf-8') == 'utf-16'
for rule in set(CAP_MERGES.values()):
    rule([], NO_ROUTES)  # total on no targets


# merge_capabilities: a family in intercepts advertises every
# supporting server's value ("code wins", D8)
class SigEverywhere(LspLogic):
    intercepts = frozenset({'signature-help'})


def init_items(lg):
    return [
        PayloadItem({'capabilities': s.caps}, s, False)
        for s in lg.servers.values()
    ]


i1 = srv('i1', signatureHelpProvider={'triggerCharacters': ['(']})
i2 = srv('i2', signatureHelpProvider={'triggerCharacters': [',']})
# signatureHelp is FIRST over every capable server: the union (RA-13)
both = make_logic([i1, i2])
got = both.merge_capabilities(init_items(both))['signatureHelpProvider']
assert got == {'triggerCharacters': ['(', ',']}, got
# merge_hover=False routes it to the primary alone, unless intercepted
plain = make_logic([i1, i2])
plain.merge_hover = False
got = plain.merge_capabilities(init_items(plain))['signatureHelpProvider']
assert got == {'triggerCharacters': ['(']}, got
wide = make_logic([i1, i2], SigEverywhere)
wide.merge_hover = False
got = wide.merge_capabilities(init_items(wide))['signatureHelpProvider']
assert got == {'triggerCharacters': ['(', ',']}, got

# RA-9: ONE rows on their own capability
for m, cap in {
    'documentSymbol': 'documentSymbolProvider',
    'rename': 'renameProvider',
    'formatting': 'documentFormattingProvider',
    'rangeFormatting': 'documentRangeFormattingProvider',
    'onTypeFormatting': 'documentOnTypeFormattingProvider',
    'willSaveWaitUntil': 'textDocumentSync.willSaveWaitUntil',
    'codeLens': 'codeLensProvider',
    'documentLink': 'documentLinkProvider',
    'foldingRange': 'foldingRangeProvider',
    'linkedEditingRange': 'linkedEditingRangeProvider',
    'inlineCompletion': 'inlineCompletionProvider',
    'prepareCallHierarchy': 'callHierarchyProvider',
    'prepareTypeHierarchy': 'typeHierarchyProvider',
    'documentColor': 'colorProvider',
}.items():
    row = METHODS['textDocument/' + m]
    assert row.strategy is Strategy.ONE and row.cap == cap, (m, row)
assert METHODS['textDocument/documentColor'].family is None

# RA-10: follow-ups pair with their parent request
for m, (pair, sub) in {
    'textDocument/prepareRename': ('rename', ('prepareProvider',)),
    'textDocument/rangesFormatting': ('rangeFormatting', ('rangesSupport',)),
    'textDocument/colorPresentation': ('documentColor', ()),
    'codeLens/resolve': ('codeLens', ('resolveProvider',)),
    'documentLink/resolve': ('documentLink', ('resolveProvider',)),
    'callHierarchy/incomingCalls': ('prepareCallHierarchy', ()),
    'callHierarchy/outgoingCalls': ('prepareCallHierarchy', ()),
    'typeHierarchy/supertypes': ('prepareTypeHierarchy', ()),
    'typeHierarchy/subtypes': ('prepareTypeHierarchy', ()),
}.items():
    row = METHODS[m]
    assert row.strategy is Strategy.PAIR, (m, row)
    assert row.pair == 'textDocument/' + pair and row.sub == sub, (m, row)
# ResolveStash (RA-19)
st = ResolveStash()
for junk in ([], 5, {'$rass': 'x'}, {'$rass': True}, None, {'$rass': 999}):
    assert st.lookup(junk) is None, junk
DOCC = ('doc', 'file:///a.py', 'textDocument/completion')
DOCA = ('doc', 'file:///a.py', 'textDocument/codeAction')
st.new_generation(DOCC)
t0 = st.wrap({'label': 'x', 'data': 7}, s1, DOCC)
e = st.lookup(t0)
assert e is not None and e.item == {'label': 'x', 'data': 7} and e.data == 7
assert e.server is s1 and e.scope == DOCC
assert t0 == {'$rass': 1} and st.lookup({'$rass': True}) is None  # bool
nodata = st.wrap({'label': 'y'}, s2, DOCC)
assert st.lookup(nodata).data is MISSING
# Other scopes' generations evict nothing here; K-1 newer keep it
for _ in range(10):
    st.new_generation(DOCA)
    st.wrap({'title': 'a'}, s1, DOCA)
for _ in range(4):
    st.new_generation(DOCC)
assert st.lookup(t0) is not None
st.new_generation(DOCC)  # the 6th: completion keeps 5
assert st.lookup(t0) is None and st.lookup(nodata) is None
# codeAction keeps 3 generations of one item each
assert st.size() == 3, st.size()
# drop_server only that server's; drop_uri the doc scopes of that URI
t1 = st.wrap({'label': 'z'}, s2, DOCC)
st.drop_server(s2)
assert st.lookup(t1) is None and st.size() == 3
DIAG = ('diag', 'file:///b.py', 's1')
t2 = st.wrap({'message': 'm'}, s1, DIAG)
st.drop_uri('file:///a.py')
assert st.size() == 1 and st.lookup(t2) is not None
st.new_generation(DIAG)
st.new_generation(DIAG)  # diag keeps 2
assert st.lookup(t2) is None
# Tokens are never reused
assert st.wrap({}, s1, DIAG)['$rass'] > t2['$rass']
# A shared token (itemDefaults.data) keeps its snapshot on resolve
sh = st.wrap({'data': 1}, s1, DIAG, shared=True)
st.update(sh, {'label': 'r', 'detail': 'd', 'data': 2})
assert st.lookup(sh).item == {'data': 1} and st.lookup(sh).data == 1
own = st.wrap({'data': 1}, s1, DIAG)
st.update(own, {'label': 'r', 'data': 2})
assert st.lookup(own).item == {'label': 'r', 'data': 2}

# RA-31 [emacs]: one responder, a client taking itemDefaults
ic = {
    'textDocument': {
        'completion': {'completionList': {'itemDefaults': ['data']}}
    }
}
il31 = make_logic([srv('c1', completionProvider={'resolveProvider': True})])
il31.client_caps = ic
(c31,) = il31.ordered
CPAR = {'textDocument': {'uri': 'file:///c.py'}}
lst = {
    'items': [
        {'label': 'a'},
        {'label': 'b', 'data': 5},
        {'label': 'c', 'command': 'x'},
    ],
    'itemDefaults': {'data': {'d': 1}, 'editRange': RG},
}
got, err = il31.process_responses(CO, [PayloadItem(lst, c31, False)], CPAR)
assert not err and got['itemDefaults']['editRange'] == RG, got
tok = got['itemDefaults']['data']
e31 = il31.resolve_stash.lookup(tok)
assert (
    e31 is not None
    and e31.shared
    and e31.data == {'d': 1}
    and e31.server is c31
)
a31, b31, c31i = got['items']
assert a31 == {'label': 'a'}, a31
assert il31.resolve_stash.lookup(b31['data']).data == 5
assert c31i == {'label': 'c', 'command': 'x'}, c31i
# The defaulted item's resolve carries the default's original data
sent = asyncio.run(
    il31.process_request(
        'completionItem/resolve', {'label': 'a', 'data': tok}, c31
    )
)
assert sent == {'label': 'a', 'data': {'d': 1}}, sent
# Without a data default every item is wrapped as before
lst = {'items': [{'label': 'a'}], 'itemDefaults': {'editRange': RG}}
got, _ = il31.process_responses(CO, [PayloadItem(lst, c31, False)], CPAR)
assert il31.resolve_stash.lookup(got['items'][0]['data']).data is MISSING
# Kate (no itemDefaults support): materialised, each item its own token
il31.client_caps = {}
lst = {'items': [{'label': 'a'}], 'itemDefaults': {'data': {'d': 1}}}
got, _ = il31.process_responses(CO, [PayloadItem(lst, c31, False)], CPAR)
assert 'itemDefaults' not in got
e31 = il31.resolve_stash.lookup(got['items'][0]['data'])
assert not e31.shared and e31.data == {'d': 1}


# RA-25: executeCommand map by rank, collision warning, tombstones
x1 = srv('x1', executeCommandProvider={'commands': ['a', 'b']})
x2 = srv('x2', executeCommandProvider={'commands': ['b', 'c']})
xl = make_logic([x1, x2])
warned = []
_saved_warn = _frassum.warn
_frassum.warn = warned.append
try:
    xl._initialize_result(list(reversed(init_items(xl))))
finally:
    _frassum.warn = _saved_warn
assert {k: s.name for k, s in xl.commands_map.items()} == {
    'a': 'x1',
    'b': 'x1',
    'c': 'x2',
}, xl.commands_map
assert warned == ['command b: x1 wins over x2'], warned
assert xl.command_tombstones == {}


def run_cmd(lg, cmd):
    params = {'command': cmd}
    return asyncio.run(
        lg.on_client_request('workspace/executeCommand', params, [x1, x2])
    )


assert run_cmd(xl, 'b') == [x1]
xl.command_tombstones['b'] = 'x1'
del xl.commands_map['b']
out = run_cmd(xl, 'b')
assert isinstance(out, DirectResponse) and out.is_error, out
assert out.payload == {
    'code': -32803,
    'message': "[rass] command 'b' belonged to x1, which exited",
}, out.payload
nope = run_cmd(xl, 'zzz')
assert isinstance(nope, DirectResponse) and nope.payload is None, nope
# a live emitter brings a buried command back
xl._record_command({'command': {'title': 'B', 'command': 'b'}}, x2)
assert run_cmd(xl, 'b') == [x2] and 'b' not in xl.command_tombstones

# RA-26: diagnostic fingerprints and the index
R = {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 3}}
R2 = {'end': R['end'], 'start': R['start']}  # same range, keys reordered
orig = {'range': R, 'code': 401, 'message': 'm', 'severity': 1, 'tags': [1]}
echo = {'range': R2, 'code': '401', 'message': 'm', 'source': 'ruff'}
assert fingerprint(orig, 'ruff') == fingerprint(echo, 'ruff')  # int vs str
assert fingerprint(echo, 'ruff') != fingerprint(echo, 'other')
assert fingerprint({**echo, 'severity': 4}, 'ruff') == fingerprint(echo, 'ruff')
assert fingerprint({**orig, 'code': None}, 'x')[1] is None
assert fingerprint({**orig, 'code': 402}, 'x') != fingerprint(orig, 'x')
assert fingerprint({**orig, 'source': 'lint'}, 'x') != fingerprint(orig, 'x')
ix = DiagIndex()
ix.replace(s1, 'u', [{**orig, 'data': 1}, {**orig, 'data': 2}, 'junk'], 's1')
assert ix.find(s1, 'u', fingerprint(echo, 'ruff')) == 1  # first match
assert ix.find(s2, 'u', fingerprint(echo, 'ruff')) is MISSING
ix.replace(s1, 'u', [{**orig}], 's1')  # a publish replaces the list
assert ix.find(s1, 'u', fingerprint(orig, 's1')) is MISSING
ix.replace(s1, 'u', [{**orig, 'data': 3}], 's1')
ix.drop_uri('u')
assert ix.find(s1, 'u', fingerprint(orig, 's1')) is MISSING

# CI-1: a dead server is never a candidate; `primary` is over live ones
d1, d2 = srv('d1', hoverProvider=True), srv('d2', hoverProvider=True)
dl = make_logic([d1, d2])
HOVER = dl.method_spec('textDocument/hover')
assert d1.death is None and not d1.dead
d1.dead, d1.death = True, 'exit code 3'
assert not dl.admits(d1, 'textDocument/hover', {}) and dl.admits(d2, 'x', {})
hc = dl.candidates('textDocument/hover', HOVER, {})
assert hc == [d2], hc
assert dl._apply_word('primary', HOVER, hc) == [d2]
assert dl._apply_word('all', HOVER, hc) == [d2]
# a class-made list passes admits() (rassum.py filters it so)
assert [t for t in [d1, d2] if dl.admits(t, 'textDocument/hover', {})] == [d2]
d2.dead = True
assert dl.candidates('textDocument/hover', HOVER, {}) == []
assert dl.select_targets('textDocument/hover', HOVER, [], {}) == []

# RA-28a: pull diagnostics are a plain row; bookkeeping in process_request
PD = 'textDocument/diagnostic'
assert METHODS[PD] == MethodSpec(
    Strategy.MERGE,
    cap='diagnosticProvider',
    merge='pull_diagnostics',
    empty={'kind': 'full', 'items': []},
), METHODS[PD]
p1 = srv('p1', diagnosticProvider={})
p2 = srv('p2', diagnosticProvider={})
pl = make_logic([p1, p2])
U = 'file:///p.py'
PP = {'textDocument': {'uri': U}}
# Not open: nobody is asked, so the client gets EMPTY
assert not pl.admits(p1, PD, PP) and pl.admits(p1, PD, None)
assert not pl.admits(p1, PD, {'textDocument': 'junk'})
got = asyncio.run(pl.on_client_request(PD, PP, [p1, p2]))
assert isinstance(got, DirectResponse) and got.payload == METHODS[PD].empty
assert got.payload is not METHODS[PD].empty
asyncio.run(
    pl.on_client_notification(
        'textDocument/didOpen',
        {
            'textDocument': {
                'uri': U,
                'version': 1,
                'text': '',
                'languageId': 'py',
            }
        },
    )
)
assert pl.admits(p1, PD, PP) and pl.admits(p1, 'textDocument/hover', PP)
assert asyncio.run(pl.on_client_request(PD, PP, [p1, p2])) == [p1, p2]
st = pl.documents[U]
assert st.inflight_pulls == {}, 'on_client_request does no bookkeeping'
# p1 has pushed; p2's pull completes the aggregation
st.inflight_pushes[id(p1)] = [{'message': 'm'}]
sent = []


async def _rec(m, prm):
    sent.append((m, prm))


pl.notify_client = _rec
assert asyncio.run(pl.process_request(PD, PP, p1)) == PP
assert st.inflight_pulls == {id(p1): -1} and not sent
asyncio.run(pl.process_request(PD, PP, p2))
assert st.inflight_pulls == {id(p1): -1, id(p2): -1}
assert st.push_dispatched and sent[0][1]['uri'] == U, sent
# Other methods leave the bookkeeping alone
st.inflight_pulls.clear()
asyncio.run(pl.process_request('textDocument/hover', PP, p1))
assert st.inflight_pulls == {}

# RA-28b: the whole METHODS table is SPEC-RA §3, restated by hand
M, O, F1, PA = Strategy.MERGE, Strategy.ONE, Strategy.FIRST, Strategy.PAIR
T = 'textDocument/'
LOC = {'merge': 'locations'}


def ms(st, fam=None, **kw):
    return MethodSpec(st, fam, **kw)


def one(fam, cap, single=False, **kw):
    return ms(O, fam, single=single, cap=cap, merge='first', **kw)


def follow(parent, fam=None, **kw):
    return ms(PA, fam, pair=parent, merge='first', **kw)


TOK = {'owner_key': 'semanticTokens', 'single': True}
RESOLVE = {'sub': ('resolveProvider',), 'echo': True}
SPEC3 = {
    'initialize': ms(Strategy.ALL),
    'shutdown': ms(Strategy.ALL),
    'workspace/executeCommand': ms(Strategy.CMD),
    T + 'hover': ms(M, 'hover', cap='hoverProvider', merge='hover'),
    T + 'signatureHelp': ms(
        F1,
        'signature-help',
        cap='signatureHelpProvider',
        merge='first',
        prefilter='signature-trigger',
    ),
    T + 'documentHighlight': ms(
        F1, 'document-highlight', cap='documentHighlightProvider', merge='first'
    ),
    T + 'selectionRange': ms(
        Strategy.PER_POS,
        'selection-range',
        cap='selectionRangeProvider',
        merge='per_pos',
    ),
    T + 'inlayHint': ms(
        M,
        'inlay-hints',
        cap='inlayHintProvider',
        merge='inlay',
        empty=[],
        wrap='doc',
        timeout_ms=2000,
    ),
    T + 'definition': ms(M, 'definition', cap='definitionProvider', **LOC),
    T + 'declaration': ms(M, 'declaration', cap='declarationProvider', **LOC),
    T + 'typeDefinition': ms(
        M, 'typeDefinition', cap='typeDefinitionProvider', **LOC
    ),
    T + 'implementation': ms(
        M, 'implementation', cap='implementationProvider', **LOC
    ),
    T + 'references': ms(
        M, 'references', cap='referencesProvider', merge='references', empty=[]
    ),
    T + 'completion': ms(
        M,
        'completion',
        cap='completionProvider',
        merge='completion',
        empty={'isIncomplete': False, 'items': []},
        wrap='doc',
        prefilter='completion-trigger',
    ),
    T + 'codeAction': ms(
        M,
        'code-action',
        cap='codeActionProvider',
        merge='concat',
        empty=[],
        wrap='doc',
    ),
    'workspace/symbol': ms(
        M,
        'workspace-symbols',
        cap='workspaceSymbolProvider',
        merge='workspace_symbols',
        empty=[],
        wrap='global',
    ),
    T + 'documentSymbol': one('document-symbols', 'documentSymbolProvider'),
    T + 'rename': one('rename', 'renameProvider', single=True),
    T + 'prepareRename': follow(
        T + 'rename', 'rename', single=True, sub=('prepareProvider',)
    ),
    T + 'formatting': one('format', 'documentFormattingProvider', single=True),
    T + 'rangeFormatting': one(
        'format', 'documentRangeFormattingProvider', single=True
    ),
    T + 'onTypeFormatting': one(
        'format-on-type', 'documentOnTypeFormattingProvider', single=True
    ),
    T + 'rangesFormatting': follow(
        T + 'rangeFormatting', 'format', single=True, sub=('rangesSupport',)
    ),
    T + 'semanticTokens/full': one(
        'semantic-tokens', 'semanticTokensProvider', **TOK
    ),
    T + 'semanticTokens/full/delta': one(
        'semantic-tokens', 'semanticTokensProvider.full.delta', **TOK
    ),
    T + 'semanticTokens/range': one(
        'semantic-tokens', 'semanticTokensProvider.range', **TOK
    ),
    T + 'willSaveWaitUntil': one(
        'will-save', 'textDocumentSync.willSaveWaitUntil', single=True
    ),
    T + 'codeLens': one('code-lens', 'codeLensProvider'),
    T + 'documentLink': one('document-links', 'documentLinkProvider'),
    T + 'foldingRange': one('folding', 'foldingRangeProvider'),
    T + 'linkedEditingRange': one(
        'linked-editing', 'linkedEditingRangeProvider'
    ),
    T + 'inlineCompletion': one(
        'inline-completion', 'inlineCompletionProvider'
    ),
    T + 'prepareCallHierarchy': one(
        'call-hierarchy', 'callHierarchyProvider', single=True
    ),
    T + 'prepareTypeHierarchy': one(
        'type-hierarchy', 'typeHierarchyProvider', single=True
    ),
    'codeLens/resolve': follow(T + 'codeLens', **RESOLVE),
    'documentLink/resolve': follow(T + 'documentLink', **RESOLVE),
    'callHierarchy/incomingCalls': follow(T + 'prepareCallHierarchy'),
    'callHierarchy/outgoingCalls': follow(T + 'prepareCallHierarchy'),
    'typeHierarchy/supertypes': follow(T + 'prepareTypeHierarchy'),
    'typeHierarchy/subtypes': follow(T + 'prepareTypeHierarchy'),
    T + 'colorPresentation': follow(T + 'documentColor', empty=[]),
    T + 'documentColor': ms(O, cap='colorProvider', merge='first', empty=[]),
    'completionItem/resolve': ms(Strategy.ORIGIN, pair=T + 'completion'),
    'codeAction/resolve': ms(Strategy.ORIGIN, pair=T + 'codeAction'),
    'inlayHint/resolve': ms(Strategy.ORIGIN, pair=T + 'inlayHint'),
    'workspaceSymbol/resolve': ms(Strategy.ORIGIN, pair='workspace/symbol'),
    T + 'diagnostic': ms(
        M,
        cap='diagnosticProvider',
        merge='pull_diagnostics',
        empty={'kind': 'full', 'items': []},
    ),
}
assert METHODS.keys() == SPEC3.keys(), METHODS.keys() ^ SPEC3.keys()
for m, want in SPEC3.items():
    assert METHODS[m] == want, (m, METHODS[m], want)
# Every prefilter names a registered filter
for m, spec in METHODS.items():
    assert spec.prefilter is None or spec.prefilter in _frassum.PREFILTERS, m

# RA-28b: initialize munging happens in process_request, once
il = make_logic([srv('i1'), srv('i2')])
i1, i2 = il.ordered
IP = {
    'processId': 1,
    'capabilities': {
        'general': {'positionEncodings': ['utf-8', 'utf-16']},
        'textDocument': {
            '$streamingDiagnostics': True,
            'hover': {'dynamicRegistration': True},
        },
    },
}
orig = copy.deepcopy(IP)
assert asyncio.run(il.on_client_request('initialize', IP, [i1, i2])) == [i1, i2]
assert IP == orig and il.client_caps == {}, 'on_client_request munges nothing'
out1 = asyncio.run(il.process_request('initialize', IP, i1))
assert il.client_caps == orig['capabilities'], il.client_caps
assert il.client_caps is not IP['capabilities']
assert il.opts.stream_diagnostics is True
caps = IP['capabilities']
assert caps['general']['positionEncodings'] == ['utf-16']
assert '$streamingDiagnostics' not in caps['textDocument']
assert caps['textDocument']['hover'] == {'dynamicRegistration': False}
assert caps['textDocument']['diagnostic'] == {'dynamicRegistration': False}
assert IP['processId'] != 1 and out1 == IP
asyncio.run(il.process_request('initialize', IP, i2))
assert il.client_caps == orig['capabilities'], 'munged once, caps kept'

# RA-32 [emacs]: fan-out param hygiene, on a copy
hl = make_logic([srv('h1'), srv('h2')])
h1, h2 = hl.ordered
TOKS = {'partialResultToken': 'p', 'workDoneToken': 'w', 'x': 1}
shared = dict(TOKS)
assert (
    asyncio.run(hl.process_request('textDocument/hover', shared, h1)) == shared
)
hl.targets = [h1, h2]
assert asyncio.run(hl.process_request('textDocument/hover', shared, h1)) == {
    'workDoneToken': 'w',
    'x': 1,
}
assert asyncio.run(hl.process_request('textDocument/hover', shared, h2)) == {
    'x': 1
}
assert shared == TOKS, 'the shared params are untouched'
assert (
    asyncio.run(
        hl.process_request(
            'textDocument/hover', {'partialResultToken': 'p'}, h1
        )
    )
    == {}
)
# Also on initialize: progress from the top-ranked server only
ip = {'capabilities': {}, 'workDoneToken': 'w'}
assert (
    asyncio.run(hl.process_request('initialize', ip, h1))['workDoneToken']
    == 'w'
)
assert 'workDoneToken' not in asyncio.run(
    hl.process_request('initialize', ip, h2)
)
hl.targets = [h2]
assert (
    asyncio.run(hl.process_request('textDocument/hover', shared, h2)) == shared
)

print('merge-unit: ok')
