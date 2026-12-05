#!/bin/bash
# request_server and request_client carry the request deadline, so a
# hook awaiting one inline stalls the dispatcher for a bounded time.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

PYTHONPATH="$(pwd)${PYTHONPATH:+:$PYTHONPATH}" RASS_TEST_DIR=$dir \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    --request-timeout-ms "$(scaled_ms 2000)" \
    --logic-class custom_logic.DeadlineLogic ./toys.py \
    2>"$dir/stderr" || fail "session"

"$PYTHON" - "$dir/s1.rec" <<'PY' || fail "s1's record"
import sys
from rassumfrassum.test2 import read_record
rec = [r for r in read_record(sys.argv[1]) if r.get('dir') == 'in']
asks = [r for r in rec if r.get('method') == 'custom/never']
assert len(asks) == 1, asks
later = rec[rec.index(asks[0]) + 1:]
assert any(
    r.get('method') == '$/cancelRequest' and r['params']['id'] == asks[0]['id']
    for r in later
), 'no $/cancelRequest for the rass request'
PY
echo "request-server-deadline: ok"
