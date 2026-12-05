#!/bin/bash
# initialize is not exempt from the request deadline: a silent primary
# gets the client -32803, and closing the client ends rass with rc 0
# and every server reaped.
cd "$(dirname "$0")"
. ../env.sh

for case in single primary both; do
    dir=$(mk_tmp)
    fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $case: $* (outputs in $dir)"; exit 1; }
    RASS_TEST_DIR=$dir RASS_TEST_CASE=$case "$PYTHON" ../yoyo.py --expect-rass-rc 0 \
        ./client.py "$(scaled_ms 8000)" --rass-- \
        --request-timeout-ms "$(scaled_ms 2000)" ./toys.py \
        2>"$dir/stderr" || fail "session"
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
    echo "initialize-never-answered: $case ok"
done
