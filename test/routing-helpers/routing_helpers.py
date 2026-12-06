"""Pure asserts over routing.py (SPEC-preset-routing §1, §9, R13)."""

from rassumfrassum.routing import (
    KindsRoute,
    RouteTable,
    merge_routes,
    parse_cli_routes,
    parse_routes,
    validate_routes,
)
from rassumfrassum.serverspec import SpecError
from rassumfrassum.strategy import METHODS, NO_ROUTES

SRC = 'preset kate-python'


def fails(raw, *parts, source=SRC):
    """parse_routes(RAW) raises SpecError whose text holds every PART."""
    try:
        parse_routes(raw, source=source)
    except SpecError as e:
        msg = str(e)
        for p in parts:
            assert p in msg, (p, msg)
        return msg
    raise AssertionError(f'no SpecError for {raw!r}')


# --- PR-1: shapes ---------------------------------------------------------

# Families are RA's METHODS families
families = {s.family for s in METHODS.values() if s.family}
assert {'format', 'code-action'} <= families
for fam in sorted(families):
    assert parse_routes({fam: 'primary'}, source=SRC) == {fam: 'primary'}

# Values: words, labels, lists of labels (normalised to tuples)
got = parse_routes(
    {'format': 'ruff', 'hover': ['s2', 's1'], 'inlay-hints': 'none'},
    source=SRC,
)
assert got == {'format': 'ruff', 'hover': ('s2', 's1'), 'inlay-hints': 'none'}

# Raw extension methods route as themselves
assert parse_routes({'tsserver/request': 's2'}, source=SRC) == {
    'tsserver/request': 's2'
}

# Unknown family without '/': did-you-mean
fails({'formating': 'ruff'}, SRC, "unknown route key 'formating'", "'format'")
fails({'xyzzy': 'ruff'}, "unknown route key 'xyzzy'")
assert 'did you mean' not in fails({'xyzzy': 'ruff'})

# Raw method that is in METHODS
fails(
    {'textDocument/prepareRename': 's1'},
    "route the 'rename' family instead of textDocument/prepareRename",
)
fails(
    {'textDocument/formatting': 's1'},
    "route the 'format' family instead of textDocument/formatting",
)
fails(
    {'callHierarchy/incomingCalls': 's1'},
    "route the 'call-hierarchy' family instead of callHierarchy/incomingCalls",
)
for m in (
    'workspace/executeCommand',
    'initialize',
    'shutdown',
    'completionItem/resolve',
    'codeAction/resolve',
    'textDocument/diagnostic',
):
    fails({m: 's1'}, f"'{m}' cannot be routed")

# Long form
got = parse_routes(
    {
        'code-action': {
            'to': 's1',
            'kinds': {
                'source.fixAll': 'ruff',
                '*': ['a', 'b'],
                'quickfix': 'all',
            },
        }
    },
    source=SRC,
)
assert got == {
    'code-action': KindsRoute(
        to='s1',
        kinds={'source.fixAll': 'ruff', '*': ('a', 'b'), 'quickfix': 'all'},
    )
}, got
assert parse_routes(
    {'code-action': {'kinds': {'source': 'none'}}}, source=SRC
) == {'code-action': KindsRoute(to=None, kinds={'source': 'none'})}

# kinds misuse
fails(
    {'format': {'kinds': {'source': 's1'}}},
    "'kinds' is only valid for code-action",
)
fails({'code-action': {'kinds': {'': 's1'}}}, 'empty kind key')
fails({'code-action': {'kinds': {'source.': 's1'}}}, 'empty kind key')
fails({'code-action': {'kinds': {}, 'merge': 'x'}}, "unknown key 'merge'")
fails({'code-action': {'to': 's1'}}, "needs 'kinds'")
fails({'code-action': {'kinds': ['source']}}, "'kinds' must be a dict")
for w in ('primary', 'first'):
    fails(
        {'code-action': {'kinds': {'K': w}}},
        f"route 'code-action' kinds 'K' -> '{w}': only labels, 'none' or "
        "'all' are allowed inside kinds",
    )
fails({'code-action': {'kinds': {'source': 3}}}, "kinds 'source'", 'got 3')

# Value not str/list/dict
fails({'format': 3}, "route 'format'", 'got 3')
fails({'format': ''}, "route 'format'")
fails({'hover': ['s1', 2]}, "route 'hover'")
assert parse_routes({'hover': ('s1',)}, source=SRC) == {'hover': ('s1',)}

# routes not a dict
fails(['format'], 'preset kate-python: routes must be a dict')
fails({3: 's1'}, 'route keys must be')


# --- PR-2: labels, intercepts, single families -----------------------------

LABELS = ['pyrefly', 'ruff']


def check(raw, labels=LABELS, intercepts=frozenset(), cls='LspLogic'):
    """(parsed, warnings) for RAW against LABELS and INTERCEPTS."""
    parsed = parse_routes(raw, source=SRC)
    warns = validate_routes(
        parsed, labels, intercepts, cls_name=cls, source=SRC
    )
    return parsed, warns


def bad(raw, *parts, **kw):
    try:
        check(raw, **kw)
    except SpecError as e:
        for p in parts:
            assert p in str(e), (p, str(e))
        return str(e)
    raise AssertionError(f'no SpecError for {raw!r}')


# Clean presets: no warnings
assert check({'format': 'ruff', 'rename': 'pyrefly'})[1] == []
assert (
    check({'hover': 'all', 'format': 'primary', 'inlay-hints': 'none'})[1] == []
)

# Unknown single label
bad(
    {'format': 'rufff'},
    "route 'format' -> 'rufff': no such server; servers: pyrefly, ruff",
)
# Unknown label inside a list: warned, skipped, the rest kept
parsed, warns = check({'hover': ['vue', 'ruff', 'pyrefly']})
assert parsed['hover'] == ('ruff', 'pyrefly'), parsed
assert len(warns) == 1 and "route 'hover'" in warns[0] and "'vue'" in warns[0]
# All unknown, or empty
bad({'hover': ['a', 'b']}, "route 'hover': no known server in [a, b]")
bad({'hover': []}, "route 'hover': no known server in []")
# Labels inside kinds and 'to' are checked the same way
bad(
    {'code-action': {'kinds': {'source.fixAll': 'eslint'}}},
    "route 'code-action' kinds 'source.fixAll' -> 'eslint': no such server",
)
bad({'code-action': {'to': 'x', 'kinds': {}}}, "'x': no such server")
parsed, warns = check(
    {'code-action': {'kinds': {'source': ['x', 'ruff'], '*': 'all'}}}
)
assert parsed['code-action'].kinds == {'source': ('ruff',), '*': 'all'}
assert len(warns) == 1

# Intercepted family
bad(
    {'hover': 's1'},
    "'hover' is handled by Vue3Logic (intercepts); remove the route",
    labels=['s1'],
    intercepts=frozenset({'hover', 'signature-help'}),
    cls='Vue3Logic',
)
assert check({'format': 's1'}, ['s1'], frozenset({'hover'}))[1] == []

# 'all' on a single-target family
for fam in ('format', 'rename', 'semantic-tokens', 'call-hierarchy'):
    bad({fam: 'all'}, f"'{fam}' cannot fan out; choose one server")
assert check({'references': 'all'})[1] == []
# A list on a single family is allowed (the highest-ranked one answers)
assert check({'format': ['ruff', 'pyrefly']})[1] == []

# Raw methods: other namespaces silent, standard LSP ones warn
assert check({'tsserver/request': 'ruff'})[1] == []
assert check({'foo/bar': 'ruff'})[1] == []
for m in ('textDocument/fooBar', 'workspace/x', '$/custom', 'window/y'):
    w = check({m: 'ruff'})[1]
    assert w == [f"route key '{m}' is not a known method; routing it anyway"]


# --- PR-3: RouteTable for plain entries ----------------------------------

assert RouteTable.from_preset(None) is NO_ROUTES
assert RouteTable.from_preset({}) is NO_ROUTES
TD = 'textDocument/'
rt = RouteTable(
    parse_routes(
        {
            'format': 's3',
            'hover': ['s2', 's1'],
            'inlay-hints': 'none',
            'tsserver/request': 'primary',
        },
        source=SRC,
    ),
    ['s1', 's2', 's3'],
)
assert rt.word(TD + 'formatting', None) == ('s3',)
assert rt.word(TD + 'rangesFormatting', None) == ('s3',)  # PAIR follow-up
assert rt.word(TD + 'hover', None) == ('s2', 's1')
assert rt.word(TD + 'inlayHint', None) == 'none'
assert rt.word('tsserver/request', None) == 'primary'
assert rt.word(TD + 'rename', None) is None  # no route: RA default
assert rt.word('codeLens/resolve', None) is None
assert rt.word('other/request', None) is None
assert rt.keeps(TD + 'codeAction', None, {}) and rt.keeps_kind(None, 'x')


# --- PR-6: label routes without the static capability ---------------------


class Srv:
    def __init__(self, label, *caps):
        self.label, self.caps = label, set(caps)

    def supports(self, cap):
        return cap in self.caps


srvs = [
    Srv('s1', 'documentFormattingProvider', 'hoverProvider'),
    Srv('s2', 'hoverProvider', 'documentRangeFormattingProvider'),
    Srv('s3'),
]
rt = RouteTable(
    parse_routes(
        {
            'format': 's3',  # s3 has neither formatting capability
            'rename': ['s1', 's2'],  # neither has renameProvider
            'hover': ['s2', 's1'],  # fine
            'document-symbols': 'primary',  # a word: not checked
            'tsserver/request': 's3',  # raw: no capability to check
            'code-action': {'to': 's1', 'kinds': {'source': 's2'}},
        },
        source=SRC,
    ),
    ['s1', 's2', 's3'],
)
got = rt.missing_caps(srvs)
assert got == [
    "route 'format' -> 's3': s3 does not advertise documentFormattingProvider",
    "route 'rename' -> 's1': s1 does not advertise renameProvider",
    "route 'rename' -> 's2': s2 does not advertise renameProvider",
    "route 'code-action' -> 's1': s1 does not advertise codeActionProvider",
    "route 'code-action' -> 's2': s2 does not advertise codeActionProvider",
], got
# One capability of the family is enough (s2 can range-format)
rt = RouteTable(parse_routes({'format': 's2'}, source=SRC), ['s1', 's2'])
assert rt.missing_caps(srvs) == []
# A label named twice warns once; a word is not a label, even when a
# server happens to be called that
rt = RouteTable(
    parse_routes(
        {
            'code-action': {'to': 's3', 'kinds': {'source': 's3'}},
            'rename': 'primary',
        },
        source=SRC,
    ),
    ['primary', 's3'],
)
assert rt.missing_caps([Srv('primary'), Srv('s3')]) == [
    "route 'code-action' -> 's3': s3 does not advertise codeActionProvider"
], rt.missing_caps([Srv('primary'), Srv('s3')])
# A label whose server is not running is PR-13's debug line, not this
rt = RouteTable(parse_routes({'format': 's9'}, source=SRC), ['s9'])
assert rt.missing_caps(srvs) == []


# --- PR-7: --route FAMILY=TARGET ------------------------------------------

assert parse_cli_routes([]) == {}
assert parse_cli_routes(['format=ruff', 'hover=pyrefly,ruff']) == {
    'format': 'ruff',
    'hover': ['pyrefly', 'ruff'],
}
# Split on the first '='; the last flag for a key wins
assert parse_cli_routes(['tsserver/request=a=b']) == {'tsserver/request': 'a=b'}
assert parse_cli_routes(['format=a', 'format=b']) == {'format': 'b'}
assert parse_cli_routes(['format=python#1']) == {'format': 'python#1'}
for bad_flag in ('format', '=ruff', 'format=', '='):
    try:
        parse_cli_routes([bad_flag])
    except SpecError as e:
        assert str(e) == f'--route {bad_flag}: --route expects FAMILY=TARGET', e
    else:
        raise AssertionError(bad_flag)


# --- PR-8: CLI > preset, per key -----------------------------------------

pre = parse_routes(
    {
        'format': 'ruff',
        'rename': 'pyrefly',
        'code-action': {'to': 'pyrefly', 'kinds': {'source': 'ruff'}},
    },
    source=SRC,
)
cli = parse_routes(parse_cli_routes(['rename=ruff', 'hover=all']), source='c')
got = merge_routes(pre, cli)
assert got == {
    'format': 'ruff',
    'rename': 'ruff',
    'code-action': KindsRoute(to='pyrefly', kinds={'source': 'ruff'}),
    'hover': 'all',
}, got
# A CLI code-action=X replaces 'to' and keeps the preset's kinds
got = merge_routes(
    pre, parse_routes({'code-action': ['ruff', 'pyrefly']}, source='c')
)
assert got['code-action'] == KindsRoute(
    to=('ruff', 'pyrefly'), kinds={'source': 'ruff'}
), got
# ... and is a plain entry when the preset has no long form
got = merge_routes({'code-action': 'ruff'}, {'code-action': 'pyrefly'})
assert got == {'code-action': 'pyrefly'}, got
assert merge_routes({}, {}) == {}
# A long form on both sides: the CLI one wins whole
new = KindsRoute(to=None, kinds={'quickfix': 'ruff'})
assert merge_routes(pre, {'code-action': new})['code-action'] is new
assert pre['code-action'].to == 'pyrefly'  # inputs untouched


# --- PR-9: code-action kinds (§3) -----------------------------------------

CA = 'textDocument/codeAction'
LABELS = ['pyrefly', 'ruff', 'mypy']


def table(route, labels=LABELS):
    return RouteTable(parse_routes({'code-action': route}, source=SRC), labels)


def only(*kinds):
    return {'context': {'diagnostics': [], 'only': list(kinds)}}


def act(kind=None):
    a = {'title': 't'}
    if kind is not None:
        a['kind'] = kind
    return a


def keeps(t, label, kind):
    """keeps() on an action of KIND agrees with keeps_kind()."""
    got = t.keeps(CA, Srv(label), act(kind))
    if kind is not None:
        assert t.keeps_kind(Srv(label), kind) == got, (label, kind)
    return got


hier = table(
    {
        'to': 'pyrefly',
        'kinds': {
            'source': 'mypy',
            'source.fixAll': 'ruff',
            'source.fixAll.ruff': ['ruff', 'pyrefly'],
            'quickfix': 'all',
            'refactor.inline': 'none',
        },
    }
)
# T(kind): longest dot-hierarchy prefix
assert hier.target('source') == ('mypy',)
assert hier.target('source.organizeImports') == ('mypy',)
assert hier.target('source.fixAll') == ('ruff',)
assert hier.target('source.fixAll.ruff') == ('ruff', 'pyrefly')
assert hier.target('source.fixAll.ruff.extra') == ('ruff', 'pyrefly')
assert hier.target('source.fixAllX') == ('mypy',)  # not a dot prefix
assert hier.target('sourcex') == ('pyrefly',)  # no key: '*' -> to
# 'all' is every label in launch order, 'none' is ()
assert hier.target('quickfix') == tuple(LABELS)
assert hier.target('refactor.inline') == ()
# '*' before to; no '*' and no to: RA default (None)
star = table({'to': 'pyrefly', 'kinds': {'*': 'ruff', 'source': 'mypy'}})
assert star.target('quickfix') == ('ruff',)
assert star.target('*') == ('ruff',)
bare = table({'kinds': {'source': 'ruff'}})
assert bare.target('quickfix') is None
assert bare.target('source.organizeImports') == ('ruff',)

# Request side (unions in launch order): union over keys narrower or broader than each `only`
# entry, plus T('*') when no key is a prefix of it
# Broader keys count too ('source' is a prefix of 'source.fixAll');
# the response side then drops mypy's source.fixAll actions
assert hier.request_targets(['source.fixAll']) == ('pyrefly', 'ruff', 'mypy')
assert hier.request_targets(['source.fixAll.ruff']) == (
    'pyrefly',
    'ruff',
    'mypy',
)
assert star.request_targets(['source.organizeImports']) == ('mypy',)
assert hier.request_targets(['source']) == ('pyrefly', 'ruff', 'mypy')
assert hier.request_targets(['source.organizeImports']) == ('mypy',)
assert hier.request_targets(['refactor']) == ('pyrefly',)  # '*' -> to
assert hier.request_targets(['refactor.inline']) == 'none'
assert hier.request_targets(['quickfix', 'source.fixAll']) == (
    'pyrefly',
    'ruff',
    'mypy',
)
assert bare.request_targets(['quickfix']) is None  # RA default
assert bare.request_targets(['source']) == ('ruff',)
assert star.request_targets(['refactor']) == ('ruff',)
# word(): with only, without only, and for advertisement (params=None)
assert hier.word(CA, {'context': {'diagnostics': []}}) == (
    'pyrefly',
    'ruff',
    'mypy',
)
assert hier.word(CA, None) == hier.word(CA, {'context': {}})
# A malformed `only` counts as none
assert hier.word(CA, {'context': {'only': [1]}}) == hier.word(CA, None)
kinds_only = table({'kinds': {'source': 'ruff', 'quickfix': 'pyrefly'}})
assert kinds_only.word(CA, None) is None  # no '*', no to: RA default
fix = table({'to': 'none', 'kinds': {'source.fixAll': 'ruff'}})
assert fix.word(CA, None) == ('ruff',)
assert fix.word(CA, only('quickfix')) == 'none'
assert fix.word(CA, only('source.fixAll.x')) == ('ruff',)
assert hier.word(CA, only('refactor')) == ('pyrefly',)
# A word in `to` stands alone; mixed with labels it widens to 'all'
assert table({'to': 'primary', 'kinds': {}}).word(CA, None) == 'primary'
prim = table({'to': 'primary', 'kinds': {'source': 'ruff'}})
assert prim.word(CA, only('quickfix')) == 'primary'
assert prim.word(CA, None) == 'all'
assert table({'to': 'all', 'kinds': {'source': 'ruff'}}).word(CA, None) == 'all'

# Response side: server in T(action.kind); kind-less uses T('*')
assert keeps(hier, 'ruff', 'source.fixAll')
assert not keeps(hier, 'mypy', 'source.fixAll')
assert keeps(hier, 'mypy', 'source.organizeImports')
assert not keeps(hier, 'ruff', 'source.organizeImports')
assert keeps(hier, 'pyrefly', 'source.fixAll.ruff')
assert keeps(hier, 'mypy', 'quickfix')
assert not keeps(hier, 'ruff', 'refactor.inline')
assert keeps(hier, 'pyrefly', None)  # kind-less: '*' -> to
assert not keeps(hier, 'ruff', None)
cmd = {'title': 'Run', 'command': 'x.run', 'arguments': []}  # bare Command
assert hier.keeps(CA, Srv('pyrefly'), cmd)
assert not hier.keeps(CA, Srv('ruff'), cmd)
assert keeps(bare, 'mypy', 'quickfix')  # RA default keeps everything
assert not keeps(bare, 'mypy', 'source')
assert keeps(prim, 'mypy', 'quickfix')  # a word `to` filters nothing
assert not keeps(fix, 'ruff', 'quickfix')  # to: none
# Other methods, and code-action without kinds, keep everything
assert hier.keeps('textDocument/completion', Srv('ruff'), act('source'))
plain = RouteTable(parse_routes({'code-action': 'ruff'}, source=SRC), LABELS)
assert plain.keeps(CA, Srv('mypy'), act('source'))
assert plain.keeps_kind(Srv('mypy'), 'source')
assert plain.request_targets(['source']) is None
# Non-dict items are kept
assert hier.keeps(CA, Srv('ruff'), None)


# --- PR-10: codeActionKinds overlap (§3 request side) -------------------


class Adv:
    def __init__(self, label, provider):
        self.label, self.caps = label, {'codeActionProvider': provider}


advs = [
    Adv('a', {'codeActionKinds': ['source.fixAll.ruff']}),
    Adv('b', {'codeActionKinds': ['source']}),
    Adv('c', {'codeActionKinds': ['quickfix']}),
    Adv('d', True),  # no kinds advertised: always kept
    Adv('e', {'codeActionKinds': []}),
    Adv('f', {'codeActionKinds': 'quickfix'}),  # malformed: as none
]


def narrowed(t, kinds, method=CA):
    return [s.label for s in t.narrow(method, only(*kinds), advs)]


assert narrowed(hier, ['source.fixAll']) == ['a', 'b', 'd', 'f']
assert narrowed(hier, ['quickfix', 'source.organizeImports']) == [
    'b',
    'c',
    'd',
    'f',
]
assert narrowed(hier, ['source.fixAllX']) == ['b', 'd', 'f']
# No `only`, another method, or no kinds route: unchanged
everyone = ['a', 'b', 'c', 'd', 'e', 'f']
assert [s.label for s in hier.narrow(CA, None, advs)] == everyone
assert narrowed(hier, ['quickfix'], 'textDocument/completion') == everyone
assert narrowed(plain, ['quickfix']) == everyone


# --- PR-14: rows() for rass check -----------------------------------------

t = RouteTable(
    parse_routes(
        {
            'format': 'ruff',
            'hover': ['s2', 's1'],
            'inlay-hints': 'none',
            'tsserver/request': 's2',
            'code-action': {
                'to': 'pyrefly',
                'kinds': {'source.fixAll': 'ruff', 'quickfix': ['a', 'b']},
            },
        },
        source=SRC,
    ),
    LABELS,
)
assert t.rows() == [
    ('format', 'ruff'),
    ('hover', 's2,s1'),
    ('inlay-hints', 'none'),
    ('tsserver/request', 's2'),
    ('code-action', 'pyrefly'),
    ('code-action[source.fixAll]', 'ruff'),
    ('code-action[quickfix]', 'a,b'),
], t.rows()
assert table({'kinds': {'*': 'all'}}).rows() == [
    ('code-action', 'default'),
    ('code-action[*]', 'all'),
]

print('routing-helpers: ok')
