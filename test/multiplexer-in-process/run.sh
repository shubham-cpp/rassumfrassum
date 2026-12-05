#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

# Real stdin is an open FIFO nobody writes (opened read-write, so it
# never reaches EOF) and real stdout is a file: rass must use neither.
dir=$(mk_tmp)
mkfifo "$dir/in"
exec 3<>"$dir/in"
rc=0
"$PYTHON" ./check.py <&3 >"$dir/out" || rc=$?
exec 3>&-
if [ -s "$dir/out" ]; then
    echo "FAIL: something was written to the real stdout:" >&2
    head -c 300 "$dir/out" >&2
    rc=1
fi
command -v gio >/dev/null && gio trash "$dir" 2>/dev/null || true
exit $rc
