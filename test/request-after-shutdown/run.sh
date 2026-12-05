#!/bin/bash
# Client messages after 'shutdown' (SPEC-core-protocol §2.2).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

"$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ../pipelined-hover-didchange/server.py --name s1 \
    --lsp-exit --record "$dir/s1.rec" --definition-delay-ms "$(scaled_ms 1500)" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir/s1.rec" <<'PY' || fail "s1's record"
import sys
from rassumfrassum.test2 import read_record
rec = [r for r in read_record(sys.argv[1]) if r.get('dir') == 'in']
methods = [r.get('method') for r in rec]
assert 'textDocument/hover' not in methods, methods
assert 'textDocument/didChange' not in methods, methods
d = next(r for r in rec if r.get('method') == 'textDocument/definition')
assert any(
    r.get('method') == '$/cancelRequest' and r['params']['id'] == d['id']
    for r in rec[rec.index(d) + 1:]
), methods
assert methods.index('shutdown') < max(
    i for i, m in enumerate(methods) if m == '$/cancelRequest'
), methods
PY
echo "request-after-shutdown: ok"
