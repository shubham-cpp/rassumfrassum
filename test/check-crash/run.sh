#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

dir=$(mk_tmp)
rc=0
CHECK_CRASH_PID_FILE="$dir/pids" rass check --json "$PWD/toys.py" \
    >"$dir/out" 2>"$dir/err" || rc=$?
if [ "$rc" != 1 ]; then
    echo "FAIL: rass check exited $rc, want 1" >&2
    cat "$dir/out" "$dir/err" >&2
    exit 1
fi
"$PYTHON" assert.py "$dir/out" || { cat "$dir/err" >&2; exit 1; }

# s2 and its grandchild are gone within one bound
[ -s "$dir/pids" ] || { echo "FAIL: no pid file" >&2; exit 1; }
"$PYTHON" - "$dir/pids" "$(scaled_ms 5000)" <<'PY' || exit 1
import sys, time
from rassumfrassum.test2 import pid_alive
pids = [int(x) for x in open(sys.argv[1]).read().split()]
deadline = time.monotonic() + int(sys.argv[2]) / 1000
while any(pid_alive(p) for p in pids):
    if time.monotonic() > deadline:
        sys.exit(f'FAIL: still alive: {[p for p in pids if pid_alive(p)]}')
    time.sleep(0.05)
PY
command -v gio >/dev/null && gio trash "$dir" 2>/dev/null || true
echo ok
