#!/bin/bash
# A framing error ends the session as stdin EOF does: rc 0, error logged,
# no server left behind.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
bound=$(scaled_ms 3000)
BOUND_MS=$bound "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    -- "$PYTHON" ../silent-targets/server.py --name s1 --pid-file "$dir/s1.pid" \
    2>"$dir/stderr" || fail session
grep -q "ERROR: .*Content-Length" "$dir/stderr" || fail "no error naming Content-Length"
wait_dead 3000 $(cat "$dir/s1.pid") || fail "s1 still alive"
echo "client-framing-fatal: ok"
