#!/bin/bash
# A streaming pull that fails is retried only on ServerCancelled (data
# missing, null, or not {retriggerRequest:false}), at most 3 times
# (SPEC-core-protocol §7.2).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/$1.stderr"; echo "FAIL: $1: $2 (outputs in $dir)"; exit 1; }

for want in nodata:4 null:4 false:1 rf-true:1 sentinel:3; do
    mode=${want%:*} n=${want#*:}
    MODE=$mode WAIT_MS=$(scaled_ms 3000) "$PYTHON" ../yoyo.py --expect-rass-rc 0 \
        ./client.py --rass-- --stream-diagnostics \
        -- "$PYTHON" ./server.py --name s1 --mode "$mode" \
        --record "$dir/$mode.rec" 2>"$dir/$mode.stderr" || fail "$mode" session
    got=$("$PYTHON" -c 'import sys; from rassumfrassum.test2 import read_record; print(sum(1 for r in read_record(sys.argv[1]) if r.get("dir") == "in" and r.get("method") == "textDocument/diagnostic"))' "$dir/$mode.rec")
    [ "$got" = "$n" ] || fail "$mode" "$got pulls, wanted $n"
    "$PYTHON" -c 'import sys; from rassumfrassum.test2 import read_record; bad = [r["params"] for r in read_record(sys.argv[1]) if r.get("method") == "textDocument/diagnostic" and "previousResultId" in r.get("params", {}) and not isinstance(r["params"]["previousResultId"], str)]; assert not bad, bad' "$dir/$mode.rec" || fail "$mode" "a non-str previousResultId"
    echo "$mode: $got pulls"
done
echo "streaming-pull-retrigger-bounded: ok"
