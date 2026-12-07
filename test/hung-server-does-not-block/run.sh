#!/bin/bash
# A server that stopped reading its stdin does not block the others,
# and the session still ends with rc 0 and the hung server reaped.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ./server.py --name s1 \
    -- "$PYTHON" ./server.py --name s2 --stall-stdin --pid-file "$dir/s2.pid" \
    2>"$dir/stderr" || fail "session"

pid=$(head -1 "$dir/s2.pid")
# SHUTDOWN_REPLY_TIMEOUT_S + EXIT_GRACE_S + terminate/kill, times 3+
wait_dead 12000 "$pid" || fail "s2 (pid $pid) still alive"
echo "hung-server-does-not-block: ok"
