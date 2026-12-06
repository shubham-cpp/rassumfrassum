#!/bin/bash
# A secondary that misses --initialize-timeout-ms is dead and reaped
# (SPEC-crash-isolation §1, R12).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $* (outputs in $dir)"; exit 1; }

RASS_TEST_DIR=$dir RASS_TEST_DELAY_MS=$(scaled_ms 2000) \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --initialize-timeout-ms "$(scaled_ms 500)" \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
grep -q "fatal" "$dir/stderr" && fail "a fatal line for a secondary"
echo "crash-initialize-timeout: ok"
