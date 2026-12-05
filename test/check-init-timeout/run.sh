#!/bin/bash
# initialize: a late reply is `timeout`, an error reply is `init-error`;
# a late primary ends the session at once
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)

check() { # MODE
    local mode=$1 rc=0
    CHECK_IT_MODE=$mode CHECK_IT_PID_FILE="$dir/$mode.pids" \
        rass check --json --timeout-ms 1000 "$PWD/toys.py" \
        >"$dir/$mode.out" 2>"$dir/$mode.err" || rc=$?
    [ $rc = 1 ] || {
        echo "FAIL: $mode: exit $rc, want 1" >&2
        cat "$dir/$mode".* >&2
        exit 1
    }
}
check slow2
check err2
start=$("$PYTHON" -c 'import time; print(time.monotonic())')
check slow1
# The spec bound, and a tighter one: no exit grace once the primary
# has timed out (the 1000 ms timer plus slack, not plus 1.5 s)
"$PYTHON" - "$start" "$(scaled_ms 6000)" $((1000 + $(scaled_ms 1000))) \
    "$dir"/slow1.pids.* <<'PY' || exit 1
import sys, time
from rassumfrassum.test2 import pid_alive
took = time.monotonic() - float(sys.argv[1])
assert took < int(sys.argv[2]) / 1000, f'FAIL: slow1 took {took:.1f}s'
assert took < int(sys.argv[3]) / 1000, f'FAIL: slow1 lingered {took:.1f}s'
pids = [int(open(f).read().split()[0]) for f in sys.argv[4:]]
assert len(pids) == 2, pids
alive = [p for p in pids if pid_alive(p)]
assert not alive, f'FAIL: still alive: {alive}'
PY

rc=0
"$PYTHON" assert.py "$dir" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
