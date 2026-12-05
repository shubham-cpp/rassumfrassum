#!/bin/bash
# Kate's ending: id-less 'shutdown' + 'exit', then, 200 ms later
# (Kate's TIMEOUT_SHUTDOWN), SIGTERM.  Run 1: no signal, rc 0.  Run 2:
# s2 ignores 'exit', so the reap is still running when SIGTERM comes:
# the collapsed schedule takes over, rc 143.  Either way no server or
# grandchild survives (SPEC-core-protocol §2.3, §2.5, §2.6).
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

srv=../lifecycle-shutdown-exit/server.py

run_case() {
    local name=$1 want=$2 s2_flag=$3 signal=$4 dir pid rass_pid
    dir=$(mk_tmp)
    fail() { tail -c 3000 "$dir/stderr"; echo "FAIL ($name): $* (outputs in $dir)"; exit 1; }
    timeout "$(scaled_ms 30000 | awk '{print $1/1000}')" \
        "$PYTHON" ../yoyo.py --expect-rass-rc "$want" ./client.py "$dir/sent" --rass-- \
        -- "$PYTHON" $srv --name s1 --spawn-grandchild --lsp-exit \
        --pid-file "$dir/s1.pid" --record "$dir/s1.rec" \
        -- "$PYTHON" $srv --name s2 "$s2_flag" --pid-file "$dir/s2.pid" \
        2>"$dir/stderr" &
    pid=$!
    if [ -n "$signal" ]; then
        "$PYTHON" - "$dir/sent" "$(scaled_ms 20000)" <<'PY' || fail "client never sent exit"
import os, sys, time
end = time.monotonic() + int(sys.argv[2]) / 1000
while not os.path.exists(sys.argv[1]):
    if time.monotonic() > end:
        sys.exit(1)
    time.sleep(0.01)
PY
        sleep 0.2
        rass_pid=$("$PYTHON" -c 'import sys; from rassumfrassum.test2 import read_record; print(next(r["params"]["processId"] for r in read_record(sys.argv[1]) if r.get("method") == "initialize" and r.get("dir") == "in"))' "$dir/s1.rec")
        kill -"$signal" "$rass_pid"
    fi
    wait "$pid" || fail "session (want rc $want)"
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

run_case exit-completes 0 --lsp-exit ""
run_case sigterm-mid-reap 143 --ignore-exit TERM
echo "kate-profile-sigterm: ok"
