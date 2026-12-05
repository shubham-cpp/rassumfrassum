#!/bin/bash
# On an aggregation timeout, the targets that have not answered get
# $/cancelRequest; the ones that answered do not.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --never-answer --record "$dir/s2.rec" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from rassumfrassum.test2 import read_record

def methods(s):
    return [
        (r['method'], r.get('id', (r.get('params') or {}).get('id')))
        for r in read_record(f'{sys.argv[1]}/{s}.rec')
        if r.get('dir') == 'in'
        and r.get('method') in ('textDocument/definition', '$/cancelRequest')
    ]

s1, s2 = methods('s1'), methods('s2')
assert [m for m, _ in s1] == ['textDocument/definition'], s1
assert [m for m, _ in s2] == ['textDocument/definition', '$/cancelRequest'], s2
assert s2[0][1] is not None and s2[0][1] == s2[1][1], s2
PY
echo "aggregation-timeout-cancels-stragglers: ok"
