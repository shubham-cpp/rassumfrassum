#!/bin/bash
# SC 10 by toy proof: kate-python and kate-ts acceptance routes over
# toy servers with the real labels and capabilities validate in rass
# check (exit 0, no route warning) and show every route, text and
# --json alike (SPEC-preset-routing SC 10, Acceptance examples).
set -e
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
# check PRESET ROW...: rc 0, no warning, each ROW in ROUTES, json same
check() {
    local p=$1 rc=0
    shift
    rass check "$PWD/$p.py" >"$dir/$p.txt" 2>"$dir/$p.err" || rc=$?
    [ "$rc" = 0 ] || { echo "FAIL: $p: rc $rc"; cat "$dir/$p.txt" "$dir/$p.err"; exit 1; }
    if grep -qi "warning" "$dir/$p.err" "$dir/$p.txt"; then
        echo "FAIL: $p: warning"; cat "$dir/$p.txt" "$dir/$p.err"; exit 1
    fi
    for row in "$@"; do
        grep -qxF -- "  $row" "$dir/$p.txt" || {
            echo "FAIL: $p: lacks '$row'"; cat "$dir/$p.txt"; exit 1; }
    done
    rass check --json "$PWD/$p.py" >"$dir/$p.json" 2>/dev/null
    "$PYTHON" same.py "$dir/$p.json" "$dir/$p.txt"
}
check kate-python-shaped \
    'format: ruff -> ruff' \
    'rename: pyrefly -> pyrefly' \
    'code-action: default -> pyrefly, ruff' \
    'code-action[source.organizeImports]: ruff -> ruff' \
    'code-action[source.fixAll]: ruff -> ruff'
E=vscode-eslint-language-server
check kate-ts-shaped \
    'format: vtsls -> vtsls' \
    "code-action: default -> vtsls, $E" \
    "code-action[source.fixAll]: $E -> $E" \
    'code-action[source.organizeImports]: vtsls -> vtsls'
echo "route-kate-shaped: ok"
