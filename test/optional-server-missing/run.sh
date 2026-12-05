#!/bin/bash
# Optional servers that cannot start are dropped with one WARN each;
# the session runs on the others, whose labels do not change.
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

err=$(mktemp)
"$PY" ../yoyo.py ./client.py --rass-- --log-level info ./preset.py 2>"$err" ||
    { cat "$err"; echo "FAIL: session"; exit 1; }
fail() { cat "$err"; echo "FAIL: $*"; exit 1; }

[ "$(grep -c "WARN: optional server 'no-such-ls' not started: " "$err")" = 1 ] ||
    fail "want one WARN for no-such-ls"
base=$("$PY" -c 'import sys,os; print(os.path.basename(sys.executable))')
[ "$(grep -c "WARN: optional server '$base#2' not started: .*cwd '/nonexistent/rass-cwd' does not exist" "$err")" = 1 ] ||
    fail "want one WARN for $base#2"
grep -q "Launching $base#3: " "$err" || fail "s3 is not labelled $base#3"
grep -q "Launching $base#2: \|Launching no-such-ls: " "$err" &&
    fail "a dropped server was launched"
grep -q '^rass: fatal' "$err" && fail "unexpected fatal line"
echo "optional-server-missing: ok"
