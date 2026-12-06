"""Pure asserts for rassumfrassum.docfilter."""

from rassumfrassum.docfilter import (
    LANGUAGE_ALIASES,
    DocKey,
    DocumentFilter,
    Selector,
    canon,
    handles,
)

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
