#!/bin/bash
# [emacs] Fan-out param hygiene (SPEC-RA §1): a request sent to more
# than one server loses partialResultToken, and only the
# highest-ranked target keeps workDoneToken; a single-target request
# keeps both.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --record "$dir/s2.rec" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from rassumfrassum.test2 import read_record

def got(label, method):
    rec = read_record(f'{sys.argv[1]}/{label}.rec')
    ps = [r['params'] for r in rec if r.get('dir') == 'in' and r.get('method') == method]
    return ps

h1, = got('s1', 'textDocument/hover')
h2, = got('s2', 'textDocument/hover')
assert 'partialResultToken' not in h1 and 'partialResultToken' not in h2, (h1, h2)
assert h1['workDoneToken'] == 'w' and 'workDoneToken' not in h2, (h1, h2)
r1, = got('s1', 'textDocument/rename')
assert r1['partialResultToken'] == 'p' and r1['workDoneToken'] == 'w', r1
assert got('s2', 'textDocument/rename') == []
PY
echo "fanout-token-stripping: ok"
