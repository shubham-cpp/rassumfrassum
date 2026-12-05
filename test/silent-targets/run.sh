#!/bin/bash
# Servers that read but never answer: each request ends at the request
# deadline, each server gets $/cancelRequest for it, and the session
# shuts down cleanly.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

RASS_TEST_DIR=$dir "$PYTHON" ../yoyo.py --expect-rass-rc 0 \
    ./client.py "$(scaled_ms 8000)" --rass-- \
    --request-timeout-ms "$(scaled_ms 2000)" ./toys.py \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from rassumfrassum.test2 import read_record
METHODS = ('textDocument/hover', 'textDocument/definition',
           'textDocument/references', 'textDocument/rename')
for s in ('s1', 's2'):
    rec = [r for r in read_record(f'{sys.argv[1]}/{s}.rec') if r.get('dir') == 'in']
    got = [r for r in rec if r.get('method') in METHODS]
    assert got, f'{s} got no requests'
    for r in got:
        later = rec[rec.index(r) + 1:]
        assert any(
            c.get('method') == '$/cancelRequest' and c['params']['id'] == r['id']
            for c in later
        ), f"{s}: no cancel after {r['method']} {r['id']}"
PY
echo "silent-targets: ok"
