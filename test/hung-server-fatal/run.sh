#!/bin/bash
# The primary: a server whose input queue passes HUNG_QUEUE_BYTES is fatal: rc 1,
# a fatal line naming it, and every server reaped.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

RASS_TEST_DIR=$dir timeout "$(scaled_ms 120000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"

grep -q "rass: fatal: server s1 stopped reading its input" "$dir/stderr" ||
    fail "no fatal line naming s1"
"$PYTHON" - "$(scaled_ms 12000)" "$dir"/s1.pid "$dir"/s2.pid <<'PY' || fail "a server is still alive"
import sys, time
from rassumfrassum.test2 import pid_alive
bound = int(sys.argv[1]) / 1000
pids = [int(open(f).readline()) for f in sys.argv[2:]]
end = time.monotonic() + bound
while any(pid_alive(p) for p in pids):
    if time.monotonic() > end:
        print('alive:', [p for p in pids if pid_alive(p)])
        sys.exit(1)
    time.sleep(0.05)
PY
echo "hung-server-fatal: ok"
