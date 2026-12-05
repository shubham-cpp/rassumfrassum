#!/bin/bash
cd $(dirname "$0")

# Server s2 will crash after initialization
# We expect rass to exit with error code 1 (and the client with 0)

# On Windows rass can't make its fatal exit while the stdin-reading
# executor thread is blocked (see the FIXME in test2.py), so this
# scenario isn't testable there
if [[ "$OSTYPE" == "msys" || "$OSTYPE" == "cygwin" || -n "$WINDIR" ]]; then
    echo "Windows, skipping test" >&2
    exit 77
fi

err=$(mktemp)
rc=0
python ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- \
    -- python ./server.py --name s1 \
    -- python ./server.py --name s2 --crash-after-init 2>"$err" || rc=$?
# main alone reports the crash: exactly one fatal line, naming the server
if [ "$(grep -c '^rass: fatal: ' "$err")" != 1 ] ||
    ! grep -q "^rass: fatal: server 'python#1' exited with code " "$err"; then
    echo "FAIL: want one 'rass: fatal: server 'python#1' exited' line" >&2
    rc=1
fi
[ $rc = 0 ] || cat "$err" >&2
exit $rc
