#!/bin/bash
# A LABEL route to a dead server replies -32803; to a server that never
# launched, EMPTY plus one debug line (SPEC-preset-routing §5, SC 12).
set -e
cd "$(dirname "$0")"
. ../env.sh

for mode in dead primary absent; do
    export ROUTE_REC=$(mk_tmp) ROUTE_MODE=$mode
    "$PYTHON" ../yoyo.py ./client.py --rass-- --log-level debug ./preset.py \
        2>"$ROUTE_REC/err" || { echo "$mode: failed"; tail -30 "$ROUTE_REC/err"; exit 1; }
    # The absent-label line: once when s2 never launched, never when
    # it launched and died
    want=0; [ $mode = absent ] && want=1
    n=$(grep -c "route 'format' -> 's2'" "$ROUTE_REC/err" || true)
    [ "$n" = $want ] || { echo "$mode: $n debug lines, want $want"; exit 1; }
done
echo "dead-label-route: ok"
