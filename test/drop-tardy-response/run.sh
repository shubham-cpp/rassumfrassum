#!/bin/bash
# Phase 1: s2 misses --initialize-timeout-ms, so it is dead (SPEC-CI §1,
# §6 as amended, S2): two Warnings, then silence.  Phase 2: a tardy
# hover reply from a live s2 is dropped (--drop-tardy).
cd "$(dirname "$0")"
. ../env.sh

dir=$(mk_tmp)
fail() { tail -c 3000 "$dir/stderr"; echo "FAIL: $phase: $* (outputs in $dir)"; exit 1; }

phase=init
RASS_TEST_PHASE=$phase RASS_TEST_DELAY_MS=$(scaled_ms 2000) \
    RASS_TEST_QUIET_MS=$(scaled_ms 2500) \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- --drop-tardy \
    --initialize-timeout-ms "$(scaled_ms 500)" \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
echo "drop-tardy-response: $phase ok"

dir=$(mk_tmp)
phase=hover
RASS_TEST_PHASE=$phase RASS_TEST_DELAY_MS=$(scaled_ms 1000) \
    RASS_TEST_QUIET_MS=$(scaled_ms 1500) \
    timeout "$(scaled_ms 60000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- --drop-tardy \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
echo "drop-tardy-response: $phase ok"
