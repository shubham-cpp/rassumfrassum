#!/bin/bash
# A server that stopped reading its stdin does not block the others,
# and the session still ends with rc 0 and the hung server reaped.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --stall-stdin --pid-file "$dir/s2.pid" \
    2>"$dir/stderr" || fail "session"

pid=$(head -1 "$dir/s2.pid")
# SHUTDOWN_REPLY_TIMEOUT_S + EXIT_GRACE_S + terminate/kill, times 3+
"$PYTHON" - "$pid" "$(scaled_ms 12000)" <<'PY' || fail "s2 (pid $pid) still alive"
import sys, time
from rassumfrassum.test2 import pid_alive
pid, bound = int(sys.argv[1]), int(sys.argv[2]) / 1000
end = time.monotonic() + bound
while pid_alive(pid):
    if time.monotonic() > end:
        sys.exit(1)
    time.sleep(0.05)
PY
echo "hung-server-does-not-block: ok"
