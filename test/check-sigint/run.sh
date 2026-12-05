#!/bin/bash
# A signal stops rass check: no report, 128+N, nothing left running
cd "$(dirname "$0")"
. ../env.sh

if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

# run_sig SIGNAL WANT-RC
run_sig() {
    local sig=$1 want=$2 dir pid rc=0 n=0
    dir=$(mk_tmp)
    # Not the rass() function: $! must be check's own pid
    CHECK_SIGINT_PID_FILE="$dir/pids" "$PYTHON" -m rassumfrassum check \
        --timeout-ms 120000 "$PWD/toys.py" >"$dir/out" 2>"$dir/err" &
    pid=$!
    # Wait until the server and its grandchild are up
    while [ "$(cat "$dir/pids" 2>/dev/null | wc -l)" -lt 2 ]; do
        n=$((n + 1))
        if [ $n -gt $(($(scaled_ms 10000) / 50)) ]; then
            echo "FAIL: $sig: the server never wrote its pids" >&2
            kill -KILL $pid
            return 1
        fi
        sleep 0.05
    done
    kill -s "$sig" $pid
    wait $pid || rc=$?
    if [ "$rc" != "$want" ]; then
        echo "FAIL: $sig: rass check exited $rc, want $want" >&2
        cat "$dir/err" >&2
        return 1
    fi
    if [ -s "$dir/out" ]; then
        echo "FAIL: $sig: a report on stdout:" >&2
        cat "$dir/out" >&2
        return 1
    fi
    "$PYTHON" - "$dir/pids" "$(scaled_ms 5000)" <<'PY' || return 1
import sys, time
from rassumfrassum.test2 import pid_alive
pids = [int(x) for x in open(sys.argv[1]).read().split()]
deadline = time.monotonic() + int(sys.argv[2]) / 1000
while any(pid_alive(p) for p in pids):
    if time.monotonic() > deadline:
        sys.exit(f'FAIL: still alive: {[p for p in pids if pid_alive(p)]}')
    time.sleep(0.05)
PY
    echo "$sig: ok"
    command -v gio >/dev/null && gio trash "$dir" 2>/dev/null
    return 0
}

rc=0
run_sig INT 130 || rc=1
run_sig TERM 143 || rc=1
exit $rc
