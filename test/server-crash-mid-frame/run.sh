#!/bin/bash
# A primary that dies partway through a frame body is a crash like any
# other: one fatal line naming it, not a stuck reader.  Reuses
# server-crash's client and server.
cd "$(dirname "$0")/../server-crash"
[ -f ../env.sh ] && . ../env.sh
PY="${PYTHON:-python}"

# Same limitation as server-crash
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

err=$(mktemp)
rc=0
"$PY" ../yoyo.py --expect-rass-rc 1 ./client_eof.py --rass-- \
    -- "$PY" ./server.py --name s1 --crash-after-init --truncate \
    -- "$PY" ./server.py --name s2 2>"$err" || rc=$?
label="$("$PY" -c 'import os, sys; print(os.path.basename(sys.argv[1]))' "$PY")"
if [ "$(grep -c '^rass: fatal: ' "$err")" != 1 ] ||
    ! grep -q "^rass: fatal: server '$label' exited with code " "$err"; then
    echo "FAIL: want one 'rass: fatal: server '$label' exited' line" >&2
    rc=1
fi
[ $rc = 0 ] || cat "$err" >&2
[ $rc = 0 ] && echo "server-crash-mid-frame: ok"
exit $rc
