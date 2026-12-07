#!/bin/bash
# A primary that misses --initialize-timeout-ms is not dead: rass warns
# and waits for it, up to the request deadline (SPEC-crash-isolation
# §1, R12, S1/S3).
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $case: $* (outputs in $dir)"; exit 1; }

case=late
RASS_TEST_DIR=$dir RASS_TEST_CASE=$case RASS_TEST_DELAY_MS=$(scaled_ms 1500) \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --initialize-timeout-ms "$(scaled_ms 500)" \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
grep -qi "warn.*s1 (primary) has not answered initialize" "$dir/stderr" ||
    fail "no warn naming s1"
grep -q "stopped (" "$dir/stderr" && fail "a server was declared dead"
echo "initialize-late-primary: $case ok"

dir=$(mk_tmp)
case=deadline
RASS_TEST_DIR=$dir RASS_TEST_CASE=$case RASS_TEST_DELAY_MS=600000 \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py --expect-rass-rc 0 ./client.py --rass-- \
    --initialize-timeout-ms "$(scaled_ms 500)" \
    --request-timeout-ms "$(scaled_ms 2000)" \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
wait_dead 8000 $(awk 'FNR == 1' "$dir"/*.pid) || fail "a server is still alive"
echo "initialize-late-primary: $case ok"
