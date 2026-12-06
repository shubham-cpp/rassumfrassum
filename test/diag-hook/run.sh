#!/bin/bash
# The diagnostic_filter hook, and a raising one failing open
# (SPEC-doc-filters §6, US4, SC 8, SC 9).
set -e
cd "$(dirname "$0")"
. ../env.sh

export DF_REC=$(mk_tmp)
err=$(mk_tmp)/err
HOOK=drop "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py
HOOK=raise "$PYTHON" ../yoyo.py ./client.py --rass-- ./preset.py 2>"$err" ||
    { cat "$err"; exit 1; }
# warn once per server, though each publishes twice
for s in s1 s2; do
    n=$(grep -c "\[$s\] diagnostic_filter failed" "$err" || true)
    [ "$n" = 1 ] || { echo "FAIL: $s warned $n times"; cat "$err"; exit 1; }
done
echo "diag-hook: ok"
