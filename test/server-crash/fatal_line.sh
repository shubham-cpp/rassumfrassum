#!/bin/bash
# fatal_line.sh CASE S1-ARGS...: the primary s1 (server-crash's server,
# run with --crash-after-init S1-ARGS) crashes; rass must print exactly
# one fatal line, from main alone, naming it.  CASE (the scenario) names
# the run in its messages.  Run by server-crash-fatal-line and
# server-crash-mid-frame.
case=$1; shift
cd "$(dirname "$0")"
. ../env.sh

# Same limitation as server-crash
skip_on_windows

err=$(mktemp)
rc=0
"$PYTHON" ../yoyo.py --expect-rass-rc 1 ./client_eof.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 --crash-after-init "$@" \
    -- "$PYTHON" ./server.py --name s2 2>"$err" || rc=$?
label="$("$PYTHON" -c 'import os, sys; print(os.path.basename(sys.argv[1]))' "$PYTHON")"
if [ "$(grep -c '^rass: fatal: ' "$err")" != 1 ] ||
    ! grep -q "^rass: fatal: server '$label' exited with code " "$err"; then
    echo "FAIL ($case): want one 'rass: fatal: server '$label' exited' line" >&2
    rc=1
fi
[ $rc = 0 ] || cat "$err" >&2
[ $rc = 0 ] && echo "$case: ok"
exit $rc
