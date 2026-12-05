#!/bin/bash
# A cancel written right after its request reaches the server after
# the request, and the client gets one -32800.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" --definition-delay-ms 300 \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir/s1.rec" <<'PY' || fail "s1's record"
import sys
from rassumfrassum.test2 import read_record
got = [r['method'] for r in read_record(sys.argv[1])
       if r.get('dir') == 'in' and r.get('method') in ('textDocument/definition', '$/cancelRequest')]
assert got == ['textDocument/definition', '$/cancelRequest'], got
PY
echo "cancel-ordered: ok"
