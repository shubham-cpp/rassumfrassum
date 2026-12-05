#!/bin/bash
# A framing error ends the session as stdin EOF does: rc 0, error logged,
# no server left behind.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }
bound=$(scaled_ms 3000)
BOUND_MS=$bound "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ../silent-targets/server.py --name s1 --pid-file "$dir/s1.pid" \
    2>"$dir/stderr" || fail session
grep -q "ERROR: .*Content-Length" "$dir/stderr" || fail "no error naming Content-Length"
"$PYTHON" - "$dir/s1.pid" "$bound" <<'PY' || fail "s1 still alive"
import sys, time
from rassumfrassum.test2 import pid_alive
pids = [int(x) for x in open(sys.argv[1]).read().split()]
end = time.monotonic() + int(sys.argv[2]) / 1000
while any(pid_alive(p) for p in pids) and time.monotonic() < end:
    time.sleep(0.05)
assert not any(pid_alive(p) for p in pids), pids
PY
echo "client-framing-fatal: ok"
