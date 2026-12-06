#!/bin/bash
# doc-filters: pure matcher/parser asserts (docfilter.py)
cd "$(dirname "$0")"
. ../env.sh
"$PYTHON" unit.py || exit 1

# A preset with a bad selector (or preset-level diagnostics.dedup)
# exits 2 before launch.
tmp=$(mk_tmp)
cat > "$tmp/bad.py" <<'PY'
def servers():
    return [{'cmd': ['no-such-server-df'], 'documents': [{}]}]
PY
cat > "$tmp/dedup.py" <<'PY'
diagnostics = {'dedup': True}
def servers():
    return [['no-such-server-df']]
PY
cat > "$tmp/alias.py" <<'PY'
language_aliases = {'kate-py': 3}
def servers():
    return [['no-such-server-df']]
PY
cat > "$tmp/rule.py" <<'PY'
import sys
def servers():
    return [{'name': 'no-such-server-df',
             'cmd': [sys.executable, '__SRV__', '--name', 'r', '--pid-file', '__PID__'],
             'diagnostics': {'ignore': [{'source': 'x'}]}}]
PY
sed -i "s|__PID__|$tmp/pid|; s|__SRV__|$PWD/../route-named-format/server.py|" "$tmp/rule.py"
for p in bad dedup alias rule; do
    out=$(rass "$tmp/$p.py" </dev/null 2>&1); rc=$?
    [ $rc = 2 ] || { echo "FAIL: $p.py exited $rc: $out"; exit 1; }
    case "$out" in *"config error"*) ;; *) echo "FAIL: $p.py: $out"; exit 1;; esac
    case "$out" in *no-such-server-df*"not found"*|*"cannot launch"*) echo "FAIL: $p.py launched: $out"; exit 1;; esac
done
rass "$tmp/dedup.py" </dev/null 2>&1 | grep -q "diagnostics.dedup: deferred to doc-dedup" ||
    { echo "FAIL: dedup message"; exit 1; }
rass "$tmp/bad.py" </dev/null 2>&1 | grep -q "server 'no-such-server-df': documents\[0\]: a filter needs" ||
    { echo "FAIL: bad selector message"; exit 1; }
[ -e "$tmp/pid" ] && { echo "FAIL: rule.py started a server"; exit 1; }
rass "$tmp/rule.py" </dev/null 2>&1 | grep -q "server 'no-such-server-df': diagnostics.ignore\[0\]: refusing a rule that can hide errors" ||
    { echo "FAIL: rail message"; exit 1; }
rass "$tmp/alias.py" </dev/null 2>&1 | grep -q "language_aliases" || { echo "FAIL: alias message: $out"; exit 1; }
echo "doc-filter-selector-unit: preset errors ok"
