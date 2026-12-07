#!/bin/bash
# A secondary whose input queue passes HUNG_QUEUE_BYTES is a death,
# not the end of the session (SPEC-crash-isolation §1, hung row).
cd "$(dirname "$0")"
. ../env.sh
dir=$(mk_tmp)

RASS_TEST_DIR=$dir timeout "$(scaled_ms 120000 | awk '{print $1/1000}')" \
    "$PYTHON" ../yoyo.py ./client.py --rass-- \
    --log-level warn ./toys.py 2>"$dir/stderr" || fail "session"
grep -q "fatal" "$dir/stderr" && fail "a fatal line for a secondary"
echo "crash-hung-secondary: ok"
