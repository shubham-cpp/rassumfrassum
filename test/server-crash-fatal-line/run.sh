#!/bin/bash
# A crashing primary gives exactly one fatal line, printed by main alone,
# naming the server.  Reuses server-crash's client and server.
cd "$(dirname "$0")/../server-crash"
. ../env.sh
PY="$PYTHON"

# Same limitation as server-crash
skip_on_windows

err=$(mktemp)
rc=0
"$PY" ../yoyo.py --expect-rass-rc 1 ./client_eof.py --rass-- \
    -- "$PY" ./server.py --name s1 --crash-after-init \
    -- "$PY" ./server.py --name s2 2>"$err" || rc=$?
label="$("$PY" -c 'import os, sys; print(os.path.basename(sys.argv[1]))' "$PY")"
if [ "$(grep -c '^rass: fatal: ' "$err")" != 1 ] ||
    ! grep -q "^rass: fatal: server '$label' exited with code " "$err"; then
    echo "FAIL: want one 'rass: fatal: server '$label' exited' line" >&2
    rc=1
fi
[ $rc = 0 ] || cat "$err" >&2
[ $rc = 0 ] && echo "server-crash-fatal-line: ok"
exit $rc
