#!/bin/bash
set -e
cd "$(dirname "$0")"
[ -f ../env.sh ] && . ../env.sh

dir=$(mk_tmp)
rc=0
CHECK_OK_RECORD_DIR=$dir rass check --json "$PWD/toys.py" >"$dir/out" 2>"$dir/err" || rc=$?
if [ "$rc" != 0 ]; then
    echo "FAIL: rass check exited $rc" >&2
    cat "$dir/out" "$dir/err" >&2
    exit 1
fi
"$PYTHON" assert.py "$dir/out" "$dir" || { cat "$dir/err" >&2; exit 1; }
command -v gio >/dev/null && gio trash "$dir" 2>/dev/null || true
