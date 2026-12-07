#!/bin/bash
# The primary: a server whose input queue passes HUNG_QUEUE_BYTES is fatal: rc 1,
# a fatal line naming it, and every server reaped.
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

RASS_TEST_DIR=$dir timeout "$(scaled_ms 120000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 1 ./client.py --rass-- \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"

grep -q "rass: fatal: server s1 stopped reading its input" "$dir/stderr" ||
    fail "no fatal line naming s1"
wait_dead 12000 $(awk 'FNR == 1' "$dir"/s1.pid "$dir"/s2.pid) ||
    fail "a server is still alive"
echo "hung-server-fatal: ok"
