#!/bin/bash
# Server progress tokens are namespaced per server (SPEC-core-protocol
# §4.2): create and $/progress agree, and a cancel reaches its owner.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

PYTHONPATH="$(pwd)${PYTHONPATH:+:$PYTHONPATH}" RASS_TEST_DIR=$dir \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    --logic-class custom_logic.TokensLogic ./toys.py \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir" <<'PY' || fail "records"
import sys
from rassumfrassum.test2 import read_record
d = sys.argv[1]
def got(name, method):
    return [r['params'] for r in read_record(f'{d}/{name}.rec')
            if r.get('dir') == 'in' and r.get('method') == method]
cancel = 'window/workDoneProgress/cancel'
assert got('s1', cancel) == [], got('s1', cancel)
c2 = got('s2', cancel)
assert len(c2) == 1 and c2[0]['token'] == 1 and type(c2[0]['token']) is int, c2
hover = got('s1', 'textDocument/hover')
assert hover and hover[0]['workDoneToken'] == 1, hover
PY
echo "progress-token-namespacing: ok"
