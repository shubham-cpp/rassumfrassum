"""Pure asserts over routing.py (SPEC-preset-routing §1, §9, R13)."""

from rassumfrassum.routing import KindsRoute, parse_routes
from rassumfrassum.serverspec import SpecError
from rassumfrassum.strategy import METHODS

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


print('routing-helpers: ok')
