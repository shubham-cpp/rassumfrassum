#!/bin/bash
# Every SPEC-preset-routing §9 error row exits 2 before any server
# launches; the warning rows start the session (SC 8).
set -e
cd "$(dirname "$0")"
. ../env.sh

export ROUTE_DIR=$(mk_tmp)
for c in $("$PYTHON" -c 'from cases import CASES; print(*CASES)'); do
    want=$("$PYTHON" -c "from cases import CASES; print(CASES['$c'][1])")
    rc=0
    ROUTE_CASE=$c rass ./bad.py </dev/null 2>"$ROUTE_DIR/$c.err" >/dev/null || rc=$?
    [ "$rc" = 2 ] || { echo "$c: rc $rc, want 2"; cat "$ROUTE_DIR/$c.err"; exit 1; }
    grep -qF -- "$want" "$ROUTE_DIR/$c.err" || {
        echo "$c: stderr lacks: $want"; cat "$ROUTE_DIR/$c.err"; exit 1; }
    [ ! -e "$ROUTE_DIR/$c.pid" ] || { echo "$c: a server launched"; exit 1; }
done
for c in $("$PYTHON" -c 'from cases import WARNINGS; print(*WARNINGS)'); do
    want=$("$PYTHON" -c "from cases import WARNINGS; print(WARNINGS['$c'][1])")
    ROUTE_CASE=$c "$PYTHON" ../yoyo.py ./client.py --rass-- ./bad.py \
        2>"$ROUTE_DIR/$c.err" || { echo "$c: session failed"; cat "$ROUTE_DIR/$c.err"; exit 1; }
    grep -qF -- "$want" "$ROUTE_DIR/$c.err" || {
        echo "$c: stderr lacks: $want"; cat "$ROUTE_DIR/$c.err"; exit 1; }
    [ -e "$ROUTE_DIR/$c.pid" ] || { echo "$c: no server launched"; exit 1; }
done
echo "route-validation: ok"
