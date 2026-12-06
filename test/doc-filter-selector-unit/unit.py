"""Pure asserts for rassumfrassum.docfilter."""

from rassumfrassum.docfilter import (
    LANGUAGE_ALIASES,
    DocConfig,
    DocKey,
    DocumentFilter,
    Selector,
    canon,
    handles,
    match_diag,
    parse_rules,
    parse_selector,
)
from rassumfrassum.serverspec import SpecError, normalize_servers

A = LANGUAGE_ALIASES


def pat(p: str) -> Selector:
    return Selector(include=(DocumentFilter(pattern=p),))


def doc(path: str, lang: str = 'python', scheme: str = 'file') -> DocKey:
    return DocKey(
        f'{scheme}://{path}' if scheme == 'file' else f'{scheme}:{path}', lang
    )


# None matches everything
assert handles(None, doc('/x/a.py'), A)
assert handles(None, DocKey('untitled:Untitled-1', ''), A)

# '**' at depth 0, 1 and 3
assert handles(pat('/p/**/a.py'), doc('/p/a.py'), A)
assert handles(pat('/p/**/a.py'), doc('/p/q/a.py'), A)
assert handles(pat('/p/**/a.py'), doc('/p/q/r/s/a.py'), A)
assert not handles(pat('/p/**/a.py'), doc('/o/a.py'), A)

# {a,b} and [!x]
s = pat('**/{pyproject,ruff}.toml')
assert handles(s, doc('/w/pyproject.toml', 'toml'), A)
assert handles(s, doc('/w/ruff.toml', 'toml'), A)
assert not handles(s, doc('/w/Cargo.toml', 'toml'), A)
assert handles(pat('**/[!x]y.py'), doc('/w/ay.py'), A)
assert not handles(pat('**/[!x]y.py'), doc('/w/xy.py'), A)

# base-less '*.toml' at depth 3
assert handles(pat('*.toml'), doc('/a/b/c/d.toml', 'toml'), A)
assert not handles(pat('*.toml'), doc('/a/b/c/d.py'), A)

# percent-decoded path
assert handles(
    pat('**/my file.py'), DocKey('file:///w/my%20file.py', 'python'), A
)

# untitled: never matches a pattern; a scheme filter does
assert not handles(pat('**'), DocKey('untitled:Untitled-1', 'python'), A)
assert not handles(pat('*'), DocKey('untitled:Untitled-1', 'python'), A)
uns = Selector(include=(DocumentFilter(scheme='untitled'),))
assert handles(uns, DocKey('untitled:Untitled-1', 'python'), A)
assert not handles(uns, doc('/w/a.py'), A)
fil = Selector(include=(DocumentFilter(scheme='file'),))
assert handles(fil, doc('/w/a.py'), A)
assert not handles(fil, DocKey('untitled:Untitled-1', 'python'), A)

# every key a filter sets must match
both = Selector(
    include=(DocumentFilter(language='python', pattern='**/src/**'),)
)
assert handles(both, doc('/w/src/a.py'), A)
assert not handles(both, doc('/w/test/a.py'), A)
assert not handles(both, doc('/w/src/a.ts', 'typescript'), A)

# languages, "*", aliases, empty languageId
py = Selector(include=(DocumentFilter(language='python'),))
assert handles(py, doc('/w/a.py'), A)
assert not handles(py, doc('/w/a.ts', 'typescript'), A)
assert not handles(py, doc('/w/a', ''), A)
star = Selector(include=(DocumentFilter(language='*'),))
assert handles(star, doc('/w/a.ts', 'typescript'), A)
assert handles(star, DocKey('untitled:U-1', 'markdown'), A)
assert not handles(star, doc('/w/a', ''), A)
sh = Selector(include=(DocumentFilter(language='shellscript'),))
assert handles(sh, doc('/w/a.sh', 'bash'), A)
assert handles(sh, doc('/w/a.sh', 'zsh'), A)
assert canon('bash', A) == 'shellscript'
assert canon('python', A) == 'python'
assert handles(
    Selector(include=(DocumentFilter(language='bash'),)),
    doc('/w/a.sh', 'sh'),
    A,
)
# preset alias passed as aliases
mine = A | {'kate-py': 'python'}
assert handles(py, doc('/w/a.py', 'kate-py'), mine)
assert not handles(py, doc('/w/a.py', 'kate-py'), A)

# exclude beats include; only-exclude includes everything
ex = Selector(
    include=(DocumentFilter(language='typescript'),),
    exclude=(DocumentFilter(pattern='**/node_modules/**'),),
)
assert handles(ex, doc('/w/a.ts', 'typescript'), A)
assert not handles(ex, doc('/w/a/node_modules/b/c/x.ts', 'typescript'), A)
only_ex = Selector(
    include=None, exclude=(DocumentFilter(pattern='**/node_modules/**'),)
)
assert handles(only_ex, doc('/w/a.css', 'css'), A)
assert handles(only_ex, DocKey('untitled:U-1', ''), A)
assert not handles(only_ex, doc('/w/node_modules/x.d.ts', 'typescript'), A)

# Windows drive paths: casefolded
w = pat('/c:/Users/**/*.PY')
assert handles(w, DocKey('file:///C:/users/Me/A.py', 'python'), A)
assert handles(w, DocKey('file:///c%3A/USERS/me/a.py', 'python'), A)
# POSIX paths are case-sensitive
assert not handles(pat('/w/A.py'), doc('/w/a.py'), A)

print('doc-filter-selector-unit: matcher ok')


def err(entry: dict, label: str = 'srv') -> str:
    try:
        parse_selector(entry, label)
    except SpecError as e:
        return str(e)
    raise AssertionError(f'no error for {entry!r}')


# no selector keys -> None (handles everything)
assert parse_selector({'cmd': ['x']}, 'x') is None
# languages is sugar for documents
sugar = parse_selector({'languages': ['python', 'toml']}, 'x')
long = parse_selector(
    {'documents': [{'language': 'python'}, {'language': 'toml'}]}, 'x'
)
assert isinstance(sugar, DocConfig) and sugar == long
assert sugar.selector == Selector(
    include=(DocumentFilter(language='python'), DocumentFilter(language='toml'))
)
# languages OR'ed with documents
both_ = parse_selector(
    {'languages': ['python'], 'documents': [{'pattern': '*.toml'}]}, 'x'
)
assert both_ is not None
assert handles(both_.selector, doc('/w/a.py'), A)
assert handles(both_.selector, doc('/w/pyproject.toml', 'toml'), A)
assert not handles(both_.selector, doc('/w/a.ts', 'typescript'), A)
# only exclude -> include everything
oe = parse_selector({'exclude': [{'pattern': '**/node_modules/**'}]}, 'x')
assert oe is not None and oe.selector is not None
assert oe.selector.include is None
assert handles(oe.selector, doc('/w/a.css', 'css'), A)
assert not handles(oe.selector, doc('/w/node_modules/a.css', 'css'), A)
# errors name the label
e = err({'documents': [{}]}, 'tw')
assert "'tw'" in e and 'at least one' in e, e
e = err({'exclude': [{}]}, 'tw')
assert "'tw'" in e and 'at least one' in e, e
e = err({'documents': [{'langauge': 'python'}]}, 'tw')
assert "'tw'" in e and 'langauge' in e, e
e = err({'languages': 'python'}, 'tw')
assert "'tw'" in e and 'list' in e, e
e = err({'languages': ['']}, 'tw')
assert "'tw'" in e, e
e = err({'documents': [{'pattern': 3}]}, 'tw')
assert "'tw'" in e and 'pattern' in e, e
e = err({'diagnostics': {'severity': ['hint']}}, 'pyrefly')
assert "'pyrefly'" in e and 'deferred to doc-dedup, not available' in e, e
e = err({'diagnostics': {'bogus': 1}}, 'pyrefly')
assert "'pyrefly'" in e and 'bogus' in e, e
e = err({'diagnostics': []}, 'pyrefly')
assert "'pyrefly'" in e, e

# through normalize_servers: ServerSpec.doc, unknown key still an error
specs = normalize_servers([['a'], {'cmd': ['b'], 'languages': ['typescript']}])
assert specs[0].doc is None
assert specs[1].doc == parse_selector({'languages': ['typescript']}, 'b')
try:
    normalize_servers([{'cmd': ['b'], 'languags': ['ts']}])
    raise AssertionError('unknown key accepted')
except SpecError as ex:
    assert 'languags' in str(ex), ex
try:
    normalize_servers([{'cmd': ['b'], 'documents': [{}]}], origins=['P: s0'])
    raise AssertionError('empty filter accepted')
except SpecError as ex:
    assert str(ex).startswith("P: s0: server 'b': "), ex

print('doc-filter-selector-unit: parser ok')

# DiagRule (SPEC-doc-filters §6)
U = 'file:///w/a.py'
D = {
    'code': 'F401',
    'source': 'Ruff',
    'severity': 2,
    'tags': [1],
    'message': 'os imported but unused',
}


def rule(r: dict):
    (got,) = parse_rules([r], 'ruff')
    return got


def m(r: dict, d: dict = D, source: str = 'Ruff', uri: str = U, lang='python'):
    return match_diag(rule(r), d, source, uri, lang, A)


# code: glob for strings, equality for ints (also their string form)
assert m({'code': 'F4*'}) and not m({'code': 'E*'})
assert m({'code': ['E1', 'F401']}) and not m({'code': ['E1', 'E2']})
assert m({'code': 401}, {**D, 'code': 401})
assert m({'code': 401}, {**D, 'code': '401'})
assert not m({'code': 402}, {**D, 'code': 401})
assert m({'code': '4*'}, {**D, 'code': 401})
assert not m({'code': '*'}, {k: v for k, v in D.items() if k != 'code'})
# source and message: re.search, the effective source passed in
assert m({'code': '*', 'source': 'uf'}) and not m(
    {'code': '*', 'source': '^uf'}
)
assert m({'code': '*', 'source': 'pyrefly'}, source='pyrefly')
assert m({'code': '*', 'message': 'imported'})
assert not m({'code': '*', 'message': '^imported'})
md = {**D, 'message': {'kind': 'markdown', 'value': 'os imported'}}
assert m({'code': '*', 'message': 'os imp'}, md)
assert not m({'code': '*', 'message': 'zzz'}, md)
# severity: numbers or names; none on the diagnostic never matches
assert m({'severity': ['warning']}) and m({'severity': [2, 3]})
assert not m({'severity': ['hint']})
nosev = {k: v for k, v in D.items() if k != 'severity'}
assert not m({'severity': ['warning', 'information', 'hint']}, nosev)
assert m({'code': 'F401'}, nosev)
# tags: any-of
assert m({'code': '*', 'tags': [2, 1]}) and not m({'code': '*', 'tags': [2]})
assert not m({'code': '*', 'tags': [1]}, {**D, 'tags': None})
# documents: §2
assert m({'code': '*', 'documents': [{'pattern': '/w/*.py'}]})
assert not m({'code': '*', 'documents': [{'pattern': '/v/*.py'}]})
assert m({'code': '*', 'documents': [{'language': 'py'}]})
assert not m({'code': '*', 'documents': [{'language': 'toml'}]})
# fields are AND'ed
assert m({'code': 'F401', 'severity': ['warning'], 'source': 'Ruff'})
assert not m({'code': 'F401', 'severity': ['hint'], 'source': 'Ruff'})
assert not m({'code': 'F401', 'severity': ['warning'], 'source': 'mypy'})
# a rule set lands on DocConfig.ignore
cfg = parse_selector({'diagnostics': {'ignore': [{'code': 'F401'}]}}, 'r')
assert cfg.selector is None and cfg.ignore == (rule({'code': 'F401'}),), cfg


def rerr(rules, label: str = 'pyrefly') -> str:
    return err({'diagnostics': {'ignore': rules}}, label)


RAILMSG = (
    'refusing a rule that can hide errors without naming a code; '
    "add severity: ['warning','information','hint']"
)
for bad, want in [
    ([{}], 'empty rule'),
    ([{'code': 'X'}, {'source': 'x'}], RAILMSG),
    ([{'severity': ['error', 'hint']}], RAILMSG),
    ([{'severity': [1]}], RAILMSG),
    ([{'code': 'X', 'message': '('}], 'bad regex'),
    ([{'code': 'X', 'source': '['}], 'bad regex'),
    ([{'code': 'X', 'cod': 1}], "unknown key 'cod'"),
    ([{'code': []}], "'code'"),
    ([{'code': True}], "'code'"),
    ([{'code': 'X', 'severity': ['fatal']}], "'severity'"),
    ([{'code': 'X', 'tags': [3]}], "'tags'"),
    ([{'code': 'X', 'documents': [{}]}], 'a filter needs'),
    ('X', 'must be a list'),
]:
    e = rerr(bad)
    assert "server 'pyrefly'" in e and want in e, (bad, e)
    if isinstance(bad, list):
        i = len(bad) - 1
        assert f'diagnostics.ignore[{i}]' in e, (bad, e)
# the rail is exactly the spec's: a codeless rule whose severity excludes 1
assert rule({'severity': ['warning', 'information', 'hint'], 'source': 'x'})
assert rule({'code': '*'})  # wildcard code passes (ED-16)

print('doc-filter-selector-unit: diagnostic rules ok')
