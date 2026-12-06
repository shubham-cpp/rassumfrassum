#!/bin/bash
# Hover waits for the top-ranked server; once it has answered
# non-empty the others get HOVER_GRACE_MS (150 ms) and are then
# cancelled (SPEC-RA §10, CONVENTIONS HOVER_POLICY).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

D500=$(scaled_ms 500) D600=$(scaled_ms 600) BOUND_MS=$(scaled_ms 1500) \
    "$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --record "$dir/s2.rec" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from rassumfrassum.test2 import read_record


def cancelled(s):
    lines, out = {}, set()
    for r in read_record(f'{sys.argv[1]}/{s}.rec'):
        if r.get('dir') != 'in':
            continue
        if r.get('method') == 'textDocument/hover':
            lines[r['id']] = r['params']['position']['line']
        elif r.get('method') == '$/cancelRequest':
            out.add(lines.get(r['params']['id']))
    return out


assert cancelled('s1') == set(), cancelled('s1')
assert cancelled('s2') == {1}, cancelled('s2')
PY
echo "hover-grace: ok"
