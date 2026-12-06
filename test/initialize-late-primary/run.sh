#!/bin/bash
# A primary that misses --initialize-timeout-ms is not dead: rass warns
# and waits for it, up to the request deadline (SPEC-crash-isolation
# §1, R12, S1/S3).
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $case: $* (outputs in $dir)"; exit 1; }

case=late
RASS_TEST_DIR=$dir RASS_TEST_CASE=$case RASS_TEST_DELAY_MS=$(scaled_ms 1500) \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --initialize-timeout-ms "$(scaled_ms 500)" \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
grep -qi "warn.*s1 (primary) has not answered initialize" "$dir/stderr" ||
    fail "no warn naming s1"
grep -q "stopped (" "$dir/stderr" && fail "a server was declared dead"
echo "initialize-late-primary: $case ok"

dir=$(mk_tmp)
case=deadline
RASS_TEST_DIR=$dir RASS_TEST_CASE=$case RASS_TEST_DELAY_MS=600000 \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    --initialize-timeout-ms "$(scaled_ms 500)" \
    --request-timeout-ms "$(scaled_ms 2000)" \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
"$PYTHON" - "$(scaled_ms 8000)" "$dir"/*.pid <<'PY' || fail "a server is still alive"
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
echo "initialize-late-primary: $case ok"
