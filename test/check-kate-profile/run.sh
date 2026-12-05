#!/bin/bash
# --client kate: Kate's initialize, its answers to server requests, and
# its id-less shutdown (which rass turns into an id'd one)
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
rc=0
CHECK_KP_RECORD=$dir/rec rass check --client kate --json \
    --settle-ms "$(scaled_ms 1000)" "$PWD/toys.py" sample.py \
    >"$dir/out.json" 2>"$dir/err" || rc=$?
[ $rc = 0 ] || { echo "FAIL: exit $rc, want 0" >&2; cat "$dir/out.json" "$dir/err" >&2; exit 1; }
rc=0
"$PYTHON" assert.py "$dir" || rc=1
[ $rc = 0 ] && { command -v gio >/dev/null && gio trash "$dir" 2>/dev/null; }
exit $rc
