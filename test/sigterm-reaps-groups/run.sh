#!/bin/bash
# SIGTERM or SIGINT: rass exits 128 + signum, and every server's process
# group dies with it, grandchildren and exit-ignoring servers included
# (SPEC-core-protocol §2.5, §2.6).
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

srv=../lifecycle-shutdown-exit/server.py

run_signal() {
    local sig=$1 want=$2 dir pid rass_pid
    dir=$(mk_tmp)
    fail() { tail -c 3000 "$dir/stderr"; echo "FAIL ($sig): $* (outputs in $dir)"; exit 1; }
    timeout "$(scaled_ms 30000 | awk '{print $1/1000}')" "$PYTHON" ../yoyo.py --expect-rass-rc "$want" ./client.py "$dir/ready" --rass-- \
        -- "$PYTHON" $srv --name s1 --spawn-grandchild --pid-file "$dir/s1.pid" \
        --record "$dir/s1.rec" \
        -- "$PYTHON" $srv --name s2 --ignore-exit --pid-file "$dir/s2.pid" \
        2>"$dir/stderr" &
    pid=$!
    "$PYTHON" - "$dir/ready" "$(scaled_ms 20000)" <<'PY' || fail "client never got ready"
import os, sys, time
end = time.monotonic() + int(sys.argv[2]) / 1000
while not os.path.exists(sys.argv[1]):
    if time.monotonic() > end:
        sys.exit(1)
    time.sleep(0.02)
PY
    rass_pid=$("$PYTHON" -c 'import sys; from rassumfrassum.test2 import read_record; print(next(r["params"]["processId"] for r in read_record(sys.argv[1]) if r.get("method") == "initialize" and r.get("dir") == "in"))' "$dir/s1.rec")
    kill -"$sig" "$rass_pid"
    wait "$pid" || fail "session (want rc $want)"
    # Collapsed graces: 2 x SIGNAL_GRACE_S, with plenty of room
    "$PYTHON" - "$(scaled_ms 3000)" $(cat "$dir/s1.pid" "$dir/s2.pid") <<'PY' || fail "a server or grandchild is still alive"
import sys, time
from rassumfrassum.test2 import pid_alive
end = time.monotonic() + int(sys.argv[1]) / 1000
pids = [int(p) for p in sys.argv[2:]]
assert len(pids) == 3, pids
while any(pid_alive(p) for p in pids):
    if time.monotonic() > end:
        sys.exit(1)
    time.sleep(0.05)
PY
    if grep -q '^rass: fatal:' "$dir/stderr"; then fail "a fatal line"; fi
}

run_signal TERM 143
run_signal INT 130
echo "sigterm-reaps-groups: ok"
