#!/bin/bash
# Client messages reach each server in client order: a hover written
# before a didChange is answered as of before it.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

"$PYTHON" ../yoyo.py ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --record "$dir/s1.rec" \
    -- "$PYTHON" ./server.py --name s2 --record "$dir/s2.rec" \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "record order"
import sys
from rassumfrassum.test2 import read_record
for s in ('s1', 's2'):
    rec = [r for r in read_record(f'{sys.argv[1]}/{s}.rec') if r.get('dir') == 'in']
    for i in range(20):
        uri = f'file:///tmp/rass-pipelined/f{i}.py'
        order = [
            r['method'] for r in rec
            if r.get('method') in ('textDocument/hover', 'textDocument/didChange', 'textDocument/definition')
            and r['params']['textDocument']['uri'] == uri
        ]
        # Both advertise hoverProvider (toy default): hover fans out
        want = ['textDocument/hover', 'textDocument/didChange', 'textDocument/definition']
        assert order == want, f'{s} f{i}: {order}'
PY
echo "pipelined-hover-didchange: ok"
